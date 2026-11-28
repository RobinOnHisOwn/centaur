module Api
  module Cli
    module V1
      class PrivateMcpRegistrationsController < ::Api::BaseController
        include CliApiAuthentication
        include PrivateMcpRegistrationActions
        skip_before_action :require_cli_admin!
        before_action :require_integrations_scope!

        private

        def require_integrations_scope!
          return if @cli_scopes.include?("cli:integrations")

          render_error(status: :forbidden, message: "personal integrations permission required")
        end
      end
    end
  end
end
