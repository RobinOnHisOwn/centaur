class PrivateMcpRegistration < ApplicationRecord
  oid_prefix "pmr"

  belongs_to :owner, class_name: "User"

  validates :name, presence: true, length: { maximum: 100 }, format: { without: /[[:cntrl:]]/, message: "must not contain control characters" }
  validates :url, presence: true, length: { maximum: 2048 }
  validate :plain_https_url

  private

  def plain_https_url
    uri = URI.parse(url.to_s)
    return if uri.is_a?(URI::HTTPS) && uri.host.present? && !uri.userinfo && !uri.query && !uri.fragment

    errors.add(:url, "must be HTTPS without credentials, query or fragment")
  rescue URI::InvalidURIError
    errors.add(:url, "is invalid")
  end
end
