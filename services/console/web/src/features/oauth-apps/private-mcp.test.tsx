import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { apiResponse, mockApi, renderRoute } from "@/test/utils";

import IntegrationsPage from "./pages/Integrations";

const base = "/api/v1/console/private_mcp_registrations";
const integrations = { data: { apps: [], presets: [], ssh_key: { configured: false } } };

afterEach(() => { vi.unstubAllGlobals(); });

it("shows a CLI-created registration on Integrations and edits that same record", async () => {
  let record = { id: "pmr_fixture", name: "Homelab", url: "https://mcp.example.test/mcp" };
  const api = mockApi({
    "GET /api/v1/console/integrations": integrations,
    [`GET ${base}`]: () => ({ data: [record], meta: { page: 1, total_pages: 1 } }),
    [`PATCH ${base}/pmr_fixture`]: ({ body }: { body: unknown }) => {
      record = { ...record, ...(body as { data: { name: string; url: string } }).data };
      return { data: record };
    },
  });
  renderRoute(<IntegrationsPage />);
  const section = await screen.findByRole("region", { name: "Private MCP servers" });
  expect(await within(section).findByText("Homelab")).toBeInTheDocument();
  expect(within(section).getByText(/configuration only/i)).toBeInTheDocument();
  await userEvent.click(within(section).getByRole("button", { name: "Edit Homelab" }));
  await userEvent.clear(screen.getByLabelText("Server name"));
  await userEvent.type(screen.getByLabelText("Server name"), "Updated");
  await userEvent.click(screen.getByRole("button", { name: "Save server" }));
  await waitFor(() => expect(api.calls(`PATCH ${base}/pmr_fixture`)).toHaveLength(1));
  expect(await within(section).findByText("Updated")).toBeInTheDocument();
});

it("creates a registration and refreshes the shared list", async () => {
  let records: { id: string; name: string; url: string }[] = [];
  const api = mockApi({
    "GET /api/v1/console/integrations": integrations,
    [`GET ${base}`]: () => ({ data: records, meta: { page: 1, total_pages: 1 } }),
    [`POST ${base}`]: ({ body }: { body: unknown }) => {
      records = [{ id: "pmr_new", ...(body as { data: { name: string; url: string } }).data }];
      return { data: records[0] };
    },
  });
  renderRoute(<IntegrationsPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Add private MCP server" }));
  expect(screen.getByLabelText("Server name")).toHaveFocus();
  await userEvent.type(screen.getByLabelText("Server name"), "Research");
  await userEvent.type(screen.getByLabelText("HTTPS endpoint"), "https://mcp.example.test/mcp");
  await userEvent.click(screen.getByRole("button", { name: "Save server" }));
  expect(await screen.findByText("Research")).toBeInTheDocument();
  expect(api.calls(`POST ${base}`)[0]?.body).toEqual({ data: { name: "Research", url: "https://mcp.example.test/mcp" } });
});

it("renders a private-registration read failure explicitly", async () => {
  mockApi({
    "GET /api/v1/console/integrations": integrations,
    [`GET ${base}`]: apiResponse(503, { error: { message: "Registration service unavailable" } }),
  });
  renderRoute(<IntegrationsPage />);
  expect(await screen.findByText(/Registration service unavailable/)).toBeInTheDocument();
});
