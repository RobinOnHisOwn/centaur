module Api
  module V1
    module Console
      class PrivateMcpRegistrationsController < BaseController
        allow_active_users
        include PrivateMcpRegistrationActions
      end
    end
  end
end
