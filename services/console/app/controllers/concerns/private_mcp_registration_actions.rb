module PrivateMcpRegistrationActions
  extend ActiveSupport::Concern

  included do
    rescue_from ActiveRecord::RecordInvalid, with: ->(error) { render_validation_error(error.record) }
    rescue_from ActiveRecord::RecordNotFound, with: -> { render_error(status: :not_found, message: "not found") }
  end

  def index
    scope = owned
    limit = pagination_limit
    page = pagination_page
    total = scope.count
    records = scope.order(:id).limit(limit).offset((page - 1) * limit)
    render json: { data: records.map { |record| payload(record) },
      meta: { page: page, limit: limit, total: total, total_pages: (total + limit - 1) / limit } }
  end

  def create
    render json: { data: payload(owned.create!(attributes_for_write)) }, status: :created
  end

  def update
    record = owned.find_by_oid!(params[:id])
    record.update!(attributes_for_write)
    render json: { data: payload(record) }
  end

  def destroy
    owned.find_by_oid!(params[:id]).destroy!
    head :no_content
  end

  private

  # Private endpoints belong to the caller even when the caller is an administrator.
  def owned = PrivateMcpRegistration.where(owner: current_user)
  def attributes_for_write = params.expect(data: [ :name, :url ])
  def payload(record) = { id: record.oid, name: record.name, url: record.url }
end
