// One embedded host and one ephemeral workspace per stdin/stdout connection.
import { createInterface } from "node:readline"
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs"
import { dirname, join } from "node:path"
import type { OpenCode } from "@opencode/sdk"

const root = "/tmp/work"
const send = (type: string, fields = {}) =>
  process.stdout.write(JSON.stringify({ type, ...fields }) + "\n")
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]()
const receive = async () => {
  const line = await lines.next()
  if (line.done) throw Error("disconnected")
  return JSON.parse(line.value)
}
type Job = {
  files: Record<string, string>, prompt: string, patterns: string[],
  context: number, output: number, timeout: number
}

// No provider key or external network. The parent chooses the model and URL.
// Serialize provider calls so response frames cannot be interleaved.
let tail = Promise.resolve()
function relay(request: Request) {
  if (request.method !== "POST" || new URL(request.url).pathname !== "/v1/chat/completions")
    return new Response(null, { status: 404 })
  let cancelled = false
  const stream = new ReadableStream({
    cancel() { cancelled = true },
    start(controller) {
      tail = tail.then(async () => {
        send("chat", { body: await request.json() })
        while (true) {
          const frame = await receive()
          if (frame.type === "end") break
          if (frame.type !== "chunk") throw Error("invalid frame")
          // The SDK can stop reading once it has a complete tool call. Drain
          // the remaining provider frames before serving the next request.
          if (!cancelled && controller.desiredSize !== null)
            controller.enqueue(Buffer.from(frame.data, "base64"))
        }
        if (!cancelled && controller.desiredSize !== null) controller.close()
      }).catch(() => { send("error", { code: "relay_failed" }) })
    },
  })
  return new Response(stream, { headers: { "Content-Type": "text/event-stream" } })
}

function collect(before: Job["files"]) {
  const changed: Job["files"] = Object.create(null)
  const seen = new Set<string>()
  let bytes = 0
  function scan(folder: string) {
    for (const item of readdirSync(join(root, folder), { withFileTypes: true })) {
      const path = join(folder, item.name)
      if (item.isDirectory()) { scan(path); continue }
      if (!item.isFile()) throw Error("unsafe file")
      const content = readFileSync(join(root, path), "utf8")
      seen.add(path)
      if (content === before[path]) continue
      bytes += Buffer.byteLength(content)
      if (bytes > 2_000_000) throw Error("oversized")
      changed[path] = content
    }
  }
  scan("")
  if (Object.keys(before).some(path => !seen.has(path))) throw Error("deletion")
  return changed
}

async function run(job: Job) {
  // Also bound orphan lifetime if the parent or Docker client dies.
  setTimeout(() => process.exit(124), (job.timeout + 10) * 1000)
  mkdirSync(root)
  for (const [path, content] of Object.entries(job.files)) {
    if (!/^(backend|frontend\/src)\/[\w./-]+$/.test(path) || path.includes("..")) throw Error("path")
    mkdirSync(dirname(join(root, path)), { recursive: true })
    writeFileSync(join(root, path), content)
  }
  const proxy = Bun.serve({ hostname: "127.0.0.1", port: 0, idleTimeout: 0, fetch: relay })
  const permissions = [
    { action: "*", resource: "*", effect: "deny" as const },
    ...Object.keys(job.files).map(resource => ({ action: "read", resource, effect: "allow" as const })),
    ...job.patterns.map(resource => ({ action: "edit", resource, effect: "allow" as const })),
  ]
  const model = { providerID: "agentforge", id: "engineer" }
  process.env.AGENTFORGE_RELAY = "local"
  const config = {
    policies: [
      { action: "tool.use", resource: "*", effect: "deny" },
      ...["read:*", "edit:*"].map(resource => ({ action: "tool.use", resource, effect: "allow" })),
      { action: "provider.use", resource: "*", effect: "deny" },
      { action: "provider.use", resource: "agentforge", effect: "allow" },
    ],
    model: "agentforge/engineer", permissions, share: "disabled", update: "disable",
    snapshots: false, formatter: false, lsp: false, automations: false,
    providers: { agentforge: {
      name: "AgentForge", env: ["AGENTFORGE_RELAY"],
      package: "@opencode/ai/providers/openai-compatible",
      settings: { baseURL: "http://127.0.0.1:" + proxy.port + "/v1" },
      models: { engineer: { name: "Engineer", capabilities: { tools: true },
        limit: { context: job.context, output: job.output } } },
    } },
  }
  mkdirSync("/tmp/home/.config/opencode", { recursive: true })
  writeFileSync("/tmp/home/.config/opencode/opencode.json", JSON.stringify(config))
  process.chdir(root)
  let phase = "startup_failed"
  let host: OpenCode.Interface | undefined
  let sessionID: string | undefined
  const abort = new AbortController()
  try {
    const { OpenCode } = await import("@opencode/sdk")
    host = await OpenCode.create()
    phase = "session_failed"
    const session = await host.sessions.create({
      location: { directory: root }, title: "Assigned source change", model, permissions,
    })
    sessionID = session.id
    send("session", { sessionID })
    phase = "stream_failed"
    const iterator = host.events.subscribe({ signal: abort.signal })[Symbol.asyncIterator]()
    const next = iterator.next()
    await host.sessions.prompt({ sessionID, text: job.prompt })
    const tools = new Map<string, string>()
    for (let entry = await next; !entry.done; entry = await iterator.next()) {
      const event = entry.value
      const data = event.data
      if (event.type === "permission.asked") {
        send("permission")
        return
      }
      if (!("sessionID" in data) || data.sessionID !== sessionID) continue
      switch (event.type) {
        case "session.tool.input.started":
          tools.set(event.data.id, event.data.name)
          send("tool", { tool: event.data.name, state: "started" })
          break
        case "session.tool.success":
        case "session.tool.failed":
          send("tool", { tool: tools.get(event.data.id), state: event.type.split(".").pop() })
          break
        case "session.retry.scheduled":
        case "session.execution.failed":
        case "session.execution.interrupted":
          send("error", { code: "model_failed" })
          return
        case "session.execution.succeeded":
          await tail
          phase = "invalid_output"
          send("result", { files: collect(job.files) })
          sessionID = undefined
          return
      }
    }
    throw Error("early EOF")
  } catch {
    send("error", { code: phase })
  } finally {
    abort.abort()
    if (host && sessionID) await host.sessions.interrupt({ sessionID }).catch(() => {})
    await host?.close()
    proxy.stop(true)
  }
}

try {
  await run(await receive())
  process.exit(0)
} catch {
  send("error", { code: "worker_failed" })
  process.exit(1)
}
