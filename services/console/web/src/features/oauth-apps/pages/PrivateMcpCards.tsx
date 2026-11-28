import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { ErrorAlert } from "@/components/alerts";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Pagination, usePageParam } from "@/components/pagination";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api";

import { removePrivateMcpRegistration, savePrivateMcpRegistration, usePrivateMcpRegistrations, type PrivateMcpRegistration } from "../api";

export function PrivateMcpCards() {
  const [page, setPage] = usePageParam("mcp_page");
  const query = usePrivateMcpRegistrations(page);
  return (
    <section aria-label="Private MCP servers" className="mt-6 space-y-4 rounded-xl border bg-card p-5">
      <h2 className="font-semibold">Private MCP servers</h2>
      <p className="text-sm text-muted-foreground">
        Configuration only: these private registrations are shared with your CLI, not other users. Saving does not connect a provider or publish tools.
      </p>
      {query.isLoading && <p className="text-sm text-muted-foreground">Loading private servers…</p>}
      {query.isError && <ErrorAlert>{errorMessage(query.error)}</ErrorAlert>}
      {query.data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            {query.data.data.map((record) => <ServerEditor key={record.id} record={record} />)}
          </div>
          <Pagination meta={query.data.meta} unit="server" onPageChange={setPage} hideSinglePage />
          <ServerEditor />
        </>
      )}
    </section>
  );
}

function ServerEditor({ record }: { record?: PrivateMcpRegistration }) {
  const queryClient = useQueryClient();
  const prefix = useId();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(form: HTMLFormElement) {
    const fields = new FormData(form);
    setBusy(true);
    setError("");
    try {
      await savePrivateMcpRegistration(queryClient, { name: String(fields.get("name")), url: String(fields.get("url")) }, record?.id);
      setOpen(false);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="min-w-0 space-y-3">
      {record && <div><h3 className="font-medium">{record.name}</h3><code className="block break-all text-xs text-muted-foreground">{record.url}</code></div>}
      {error && <ErrorAlert>{error}</ErrorAlert>}
      {open ? (
        <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); void save(event.currentTarget); }}>
          <label htmlFor={`${prefix}-name`}>Server name</label>
          <Input id={`${prefix}-name`} name="name" defaultValue={record?.name} required maxLength={100} disabled={busy} autoFocus />
          <label htmlFor={`${prefix}-url`}>HTTPS endpoint</label>
          <Input id={`${prefix}-url`} name="url" type="url" defaultValue={record?.url} required maxLength={2048} disabled={busy} />
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy}>Save server</Button>
            <Button type="button" variant="outline" disabled={busy} onClick={() => setOpen(false)}>Cancel</Button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={busy} aria-label={record ? `Edit ${record.name}` : undefined} onClick={() => setOpen(true)}>
            {record ? "Edit" : "Add private MCP server"}
          </Button>
          {record && <ConfirmDialog trigger={<Button variant="outline" disabled={busy}>Remove</Button>}
            title={`Remove ${record.name}?`} description="Removes this private registration only, not a provider account or credential."
            confirmLabel="Remove server" onConfirm={() => removePrivateMcpRegistration(queryClient, record.id)} />}
        </div>
      )}
    </div>
  );
}
