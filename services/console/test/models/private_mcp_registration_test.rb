require "test_helper"

class PrivateMcpRegistrationTest < ActiveSupport::TestCase
  test "control characters are not valid server names" do
    record = PrivateMcpRegistration.new(owner: users(:member_user), name: "bad\nname", url: "https://mcp.example.test/mcp")
    assert_not record.valid?
  end

  test "deleting an owner cleans up the private registration" do
    user = User.create!(email: "private-mcp-owner@example.test", status: :active)
    record = PrivateMcpRegistration.create!(owner: user, name: "Research", url: "https://mcp.example.test/mcp")
    user.destroy!
    assert_not PrivateMcpRegistration.exists?(record.id)
  end
end
