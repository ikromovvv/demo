const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flushActions } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const api = require("../lib/api.ts");

const source = readFileSync(require.resolve("../lib/support-files.ts"), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } });
const evaluate = compileFunction(outputText, ["require", "exports", "document", "window"]);

function helpers(document = {}, window = {}) {
  const exports = {};
  evaluate((name) => name === "./api" ? api : require(name), exports, document, window);
  return exports;
}

test("support submission keeps JSON for text-only replies and multipart for staff notes", async (t) => {
  const { submitTicket } = helpers();
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ id: 3, messages: [] }));
  const log = new File(["detail"], "trace.log");
  await submitTicket({ subject: "Bug", body: "Steps" }, [log]);
  await submitTicket({ body: "Public reply" }, [], 3);
  await submitTicket({ body: "Staff note", internal: true }, [log], 3, true);

  const [[create, createOptions], [reply, replyOptions], [staff, staffOptions]] = fetch.mock.calls.map((call) => call.arguments);
  assert.equal(create, `${api.API_URL}/support/tickets`);
  assert.equal(createOptions.method, "POST");
  assert.equal(createOptions.body.get("subject"), "Bug");
  assert.equal(await createOptions.body.get("attachments").text(), "detail");
  assert.equal(createOptions.headers["Content-Type"], undefined);
  assert.equal(reply, `${api.API_URL}/support/tickets/3`);
  assert.deepEqual(JSON.parse(replyOptions.body), { body: "Public reply" });
  assert.equal(replyOptions.headers["Content-Type"], "application/json");
  assert.equal(staff, `${api.API_URL}/admin/support/3`);
  assert.equal(staffOptions.body.get("internal"), "true");
});

test("private downloads use the ticket route without following redirects", async (t) => {
  let downloads = 0;
  const link = { click: () => downloads++ };
  const { downloadTicketFile } = helpers({ createElement: () => link }, { setTimeout: (fn) => fn() });
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response("detail"));
  const file = { id: "file-id", filename: "trace.log", size: 6 };
  await downloadTicketFile(3, file, true);
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.equal(url, `${api.API_URL}/admin/support/3/attachments/file-id`);
  assert.equal(options.redirect, "error");
  assert.equal(options.cache, "no-store");
  assert.equal(link.download, file.filename);
  assert.equal(downloads, 1);
  fetch.mock.mockImplementation(async () => new Response(null, { status: 404 }));
  await assert.rejects(downloadTicketFile(3, file), /404/);
  assert.equal(downloads, 1);
});

test("a late staff ticket response cannot redirect another ticket's selected file", async () => {
  const first = { id: 11, subject: "First", status: "open", messages: [] };
  const second = { id: 22, subject: "Second", status: "open", messages: [] };
  const pending = new Map();
  const submissions = [];
  const source = readFileSync(require.resolve("../app/(app)/admin/page.tsx"), "utf8");
  const { outputText } = ts.transpileModule(`${source}\nexport { SupportDesk };`, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  });
  const render = compileFunction(outputText, ["require", "exports"]);
  const hooks = ["active", "", false, [first, second]];
  const exports = {};
  const file = new File(["Private B"], "second-ticket.log");
  let index = 0;
  render((id) => {
    if (id === "react") return {
      useCallback: (callback) => callback,
      useEffect: () => {},
      useRef: (current) => {
        const position = index++;
        return hooks[position] ?? (hooks[position] = { current });
      },
      useState: (initial) => {
        const position = index++;
        if (!(position in hooks)) hooks[position] = initial;
        return [hooks[position], (value) => { hooks[position] = value; }];
      },
    };
    if (id === "@/lib/api") return {
      staffTicket: (ticket) => new Promise((resolve) => pending.set(ticket, resolve)),
      staffTickets: async () => ({ results: [first, second], counts: {} }),
    };
    if (id === "@/lib/support-files") return {
      ticketFiles: (form) => form.files,
      submitTicket: async (fields, files, ticket) => {
        submissions.push({ fields, files, ticket });
        return second;
      },
    };
    if (id === "@/components/SupportAttachments") return { SupportFiles: () => null, SupportFilePicker: () => null };
    if (id === "@/lib/i18n") return { useT: () => (key) => key };
    return require(id);
  }, exports);

  function find(predicate) {
    index = 0;
    const nodes = [exports.SupportDesk()];
    while (nodes.length) {
      const node = nodes.shift();
      if (isValidElement(node)) {
        if (predicate(node)) return node;
        nodes.push(...Children.toArray(node.props.children));
      }
    }
  }

  find((node) => node.type === "button" && node.key?.endsWith("$11")).props.onClick();
  find((node) => node.type === "button" && node.key?.endsWith("$22")).props.onClick();
  pending.get(second.id)(second);
  await flushActions();
  find((node) => node.type === "textarea").props.onChange({ target: { value: "Only for ticket B" } });
  const draft = { files: [file], reset: () => {} };
  pending.get(first.id)(first);
  await flushActions();
  const form = find((node) => node.type === "form");
  assert.ok(form.key?.endsWith("$22"));
  form.props.onSubmit({ preventDefault: () => {}, currentTarget: draft });
  await flushActions();
  assert.deepEqual(submissions, [{ fields: { body: "Only for ticket B", internal: false }, files: [file], ticket: 22 }]);
});
