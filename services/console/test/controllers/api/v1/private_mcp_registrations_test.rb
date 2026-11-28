require "test_helper"
require "openssl"
require "tempfile"

class PrivateMcpRegistrationsTest < ActionDispatch::IntegrationTest
  UI = "/api/v1/console/private_mcp_registrations"
  CLI = "/api/cli/v1/mcp/registrations"

  setup do
    @key = Tempfile.new("private-mcp-cli-key", "/tmp")
    @key.chmod(0o600)
    @key.write(OpenSSL::PKey::RSA.generate(2048).to_pem)
    @key.flush
    @env = {
      "CENTAUR_CLI_AUTH_ENABLED" => "true",
      "CENTAUR_CLI_SIGNING_KEY_FILE" => @key.path,
      "CENTAUR_CLI_SESSION_RESOURCE" => "https://api.example.test/api/cli/v1",
      "CENTAUR_CONSOLE_PUBLIC_URL" => "https://console.example.test"
    }
    @old = @env.keys.index_with { |key| ENV[key] }
    @env.each { |key, value| ENV[key] = value }
  end

  teardown do
    @old.each { |key, value| value.nil? ? ENV.delete(key) : ENV[key] = value }
    @key.close!
  end

  test "CLI and UI manage the same owned record without creating apps or grants" do
    owner = users(:member_user)
    headers = cli_headers(owner)
    assert_no_difference [ "OauthApp.count", "Grant.count", "BrokerCredential.count", "Principal.count", "ApiClient.count" ] do
      post CLI, params: attributes, headers: headers, as: :json
      assert_response :created
    end
    id = json_body.dig("data", "id")
    assert_match(/\Apmr_/, id)
    sign_in_console(owner)
    get UI
    assert_response :ok
    assert_equal [ id ], json_body.fetch("data").pluck("id")
    assert_equal "Homelab", json_body.dig("data", 0, "name")
    patch "#{UI}/#{id}", params: { data: { name: "Updated" } }, headers: csrf_headers, as: :json
    assert_response :ok
    get CLI, headers: headers
    assert_response :ok
    assert_equal "Updated", json_body.dig("data", 0, "name")
    delete "#{CLI}/#{id}", headers: headers
    assert_response :no_content
    get UI
    assert_empty json_body.fetch("data")
  end

  test "UI creation is visible to CLI and no administrator can manage another owner's record" do
    sign_in_console(users(:member_user))
    post UI, params: attributes, headers: csrf_headers, as: :json
    assert_response :created
    id = json_body.dig("data", "id")
    get CLI, headers: cli_headers(users(:member_user))
    assert_equal [ id ], json_body.fetch("data").pluck("id")
    sign_in_console(users(:acme_admin))
    get UI
    assert_empty json_body.fetch("data")
    patch "#{UI}/#{id}", params: { data: { name: "stolen" } }, headers: csrf_headers, as: :json
    assert_response :not_found
    delete "#{CLI}/#{id}", headers: cli_headers(users(:acme_admin))
    assert_response :not_found
  end

  test "UI requires the active session and CSRF while CLI requires its own audience and integration scope" do
    assert_active_user_api :get, UI
    sign_in_console(users(:member_user))
    post UI, params: attributes, as: :json
    assert_response :forbidden
    get CLI
    assert_response :unauthorized
    get CLI, headers: bearer_headers
    assert_response :unauthorized
    get CLI, headers: cli_headers(users(:member_user), scopes: [ "cli:identity" ])
    assert_response :forbidden
    get CLI, headers: cli_headers(users(:member_user), resource: CliOauth.session_resource)
    assert_response :unauthorized
    get UI, headers: cli_headers(users(:member_user))
    assert_response :forbidden
  end

  test "revocation and disabled users invalidate private CLI management immediately" do
    user = users(:member_user)
    headers = cli_headers(user)
    get CLI, headers: headers
    assert_response :ok
    @connection.revoke!
    get CLI, headers: headers
    assert_response :unauthorized
    headers = cli_headers(user)
    user.update!(status: :disabled)
    post CLI, params: attributes, headers: headers, as: :json
    assert_response :unauthorized
  end

  test "pagination filters ownership before applying limits" do
    owner = users(:member_user)
    [ owner, users(:acme_admin), owner ].each_with_index do |user, index|
      post CLI, params: { data: attributes[:data].merge(name: "server-#{index}") }, headers: cli_headers(user), as: :json
      assert_response :created
    end
    get CLI, params: { limit: 1 }, headers: cli_headers(owner)
    assert_response :ok
    assert_equal 2, json_body.dig("meta", "total")
    assert_equal [ "server-0" ], json_body.fetch("data").pluck("name")
    get CLI, params: { limit: 1, page: 2 }, headers: cli_headers(owner)
    assert_equal [ "server-2" ], json_body.fetch("data").pluck("name")
  end

  test "registration rejects malformed URLs and names without exposing the supplied URL" do
    headers = cli_headers(users(:member_user))
    [ "http://remote.example/mcp", "https://user:synthetic-secret@remote.example/mcp",
      "https://remote.example/mcp?token=synthetic-secret", "https://remote.example/mcp#token" ].each do |url|
      post CLI, params: { data: { name: "bad", url: url } }, headers: headers, as: :json
      assert_response :unprocessable_entity
      assert_not_includes response.body, "synthetic-secret"
      assert_equal "[FILTERED]", request.filtered_parameters.dig("data", "url")
    end
    post CLI, params: { data: { name: "   ", url: "https://mcp.example.test/mcp" } }, headers: headers, as: :json
    assert_response :unprocessable_entity
  end

  private

  def attributes = { data: { name: "Homelab", url: "https://mcp.example.test/mcp" } }

  def cli_headers(user, scopes: CliOauth::SCOPES, resource: CliOauth.console_resource)
    @connection, raw = CliOauth.issue_refresh(user: user, scopes: scopes, resources: CliOauth.resources)
    token = CliOauth.token_response(@connection, raw, resource).fetch(:access_token)
    { "Authorization" => "Bearer #{token}" }
  end
end
