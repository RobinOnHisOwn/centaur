require "test_helper"
require "openssl"
require "tempfile"
require "puma"

class PrivateMcpCliTest < ActionDispatch::IntegrationTest
  # Puma must see the rows through its own connection, not a test transaction.
  self.use_transactional_tests = false

  test "the real CLI creates a record which the UI reads and edits before CLI removal" do
    binary = ENV["CENTAUR_CLI_TEST_BINARY"]
    skip "set CENTAUR_CLI_TEST_BINARY to run the executable acceptance check" unless binary
    user = create_console_user
    key = Tempfile.new("private-mcp-cli-key", "/tmp")
    key.chmod(0o600)
    key.write(OpenSSL::PKey::RSA.generate(2048).to_pem)
    key.flush
    server = Puma::Server.new(Rails.application, nil, log_writer: Puma::LogWriter.strings)
    server.add_tcp_listener("127.0.0.1", 0)
    origin = "http://127.0.0.1:#{server.connected_ports.first}"
    server.run
    with_env("CENTAUR_CLI_AUTH_ENABLED" => "true", "CENTAUR_CLI_SIGNING_KEY_FILE" => key.path) do
      CliOauth.stub(:base, origin) do
        CliOauth.stub(:session_resource, "#{origin}/session/api/cli/v1") do
          _connection, raw = CliOauth.issue_refresh(user: user, scopes: CliOauth::SCOPES, resources: CliOauth.resources)
          Dir.mktmpdir("centaur-cli-acceptance-", "/tmp") do |dir|
            config = File.join(dir, "config.json")
            File.write(config, { browser: { server: origin, issuer: "#{origin}/cli",
              token_endpoint: "#{origin}/cli/oauth/token", revocation_endpoint: "#{origin}/cli/oauth/revoke",
              console_resource: CliOauth.console_resource, session_resource: CliOauth.session_resource,
              refresh_token: raw, user: user.oid, prefix: "personal:#{user.oid}:" } }.to_json, perm: 0o600)
            cli = lambda do |*args|
              env = ENV.keys.grep(/\ACENTAUR_/).index_with { nil }.merge("CENTAUR_CONFIG" => config)
              out, err, status = Open3.capture3(env, binary, "integrations", "servers", *args)
              assert status.success?, "CLI failed: #{err}"
              JSON.parse(out)
            end
            created = cli.call("add", "Homelab", "--url", "https://mcp.example.test/mcp")
            id = created.dig("data", "id")
            assert_equal user.id, PrivateMcpRegistration.find_by_oid!(id).owner_id
            sign_in_console(user)
            get "/api/v1/console/private_mcp_registrations"
            assert_response :ok
            assert_equal [ id ], json_body.fetch("data").pluck("id")
            patch "/api/v1/console/private_mcp_registrations/#{id}", params: { data: { name: "UI update" } }, headers: csrf_headers, as: :json
            assert_response :ok
            assert_equal "UI update", cli.call("list").dig("data", 0, "name")
            cli.call("remove", id, "--yes")
            assert_not PrivateMcpRegistration.exists?(owner: user)
          end
        end
      end
    end
  ensure
    server&.stop(true)
    key&.close!
    if user
      PrivateMcpRegistration.where(owner: user).delete_all
      CliOauthRefreshToken.where(user: user).delete_all
      user.destroy!
    end
  end
end
