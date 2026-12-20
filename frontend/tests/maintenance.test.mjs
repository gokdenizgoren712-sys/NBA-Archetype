// Bakım sayfası yalnız gerçek bakımda açılır; kodlu 503'ler sayfanın kendi durumuna düşer.
import test from "node:test";
import assert from "node:assert/strict";
import { bodyIsMaintenance, isMaintenanceResponse } from "../src/lib/maintenance.js";

const res = (status, body, raw) => new Response(raw ?? JSON.stringify(body), { status });

test("bakım gövdesi: kodsuz ya da code:'maintenance' → bakım", () => {
  assert.equal(bodyIsMaintenance({ detail: "Primary Arch is down for maintenance." }), true);
  assert.equal(bodyIsMaintenance({ detail: "x", code: "maintenance" }), true);
  assert.equal(bodyIsMaintenance(null), true);
});

test("kodlu 503'ler bakım değil", () => {
  for (const code of ["history.no_data", "assistant.unavailable", "capspace.board_building"]) {
    assert.equal(bodyIsMaintenance({ detail: "x", code }), false, code);
  }
  assert.equal(bodyIsMaintenance({ detail: { code: "history.no_data", message: "x" } }), false);
});

test("isMaintenanceResponse: yalnız 503; JSON olmayan 503 (proxy) bakım sayılır", async () => {
  assert.equal(await isMaintenanceResponse(res(200, {})), false);
  assert.equal(await isMaintenanceResponse(res(500, { detail: "x" })), false);
  assert.equal(await isMaintenanceResponse(res(503, { detail: "m" })), true);
  assert.equal(await isMaintenanceResponse(res(503, { detail: "x", code: "history.no_data" })), false);
  assert.equal(await isMaintenanceResponse(res(503, null, "<html>Bad gateway</html>")), true);
});
