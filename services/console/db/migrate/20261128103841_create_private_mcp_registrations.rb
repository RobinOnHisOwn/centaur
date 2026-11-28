class CreatePrivateMcpRegistrations < ActiveRecord::Migration[8.1]
  def change
    create_table :private_mcp_registrations do |t|
      t.references :owner, null: false, foreign_key: { to_table: :users }
      t.string :name, null: false, limit: 100
      t.string :url, null: false, limit: 2048

      t.timestamps
    end
  end
end
