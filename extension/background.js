// Keeps the job of each tab and is the only part that talks to the MCP server on this computer.
const api = globalThis.browser ?? chrome;
const address = (job, path) => `http://127.0.0.1:${job.port}/${path}?token=${job.token}`;

async function handle(message, tab) {
  const key = `tab${tab}`;
  if (message.type === "start") {
    const job = { port: message.port, token: message.token };
    const reply = await fetch(address(job, "job"));
    if (!reply.ok) return null;
    Object.assign(job, await reply.json(), { stage: "open" });
    await api.storage.session.set({ [key]: job });
    return job;
  }
  const job = (await api.storage.session.get(key))[key];
  if (!job) return null;
  if (message.type === "get") return job;
  if (message.type === "stage") {
    await api.storage.session.set({ [key]: { ...job, stage: message.stage } });
    return true;
  }
  if (message.type === "result") {
    await api.storage.session.remove(key);
    const reply = await fetch(address(job, "result"), { method: "POST", body: JSON.stringify(message.data) });
    return reply.ok;
  }
  return null;
}

api.runtime.onMessage.addListener((message, sender, respond) => {
  if (!sender.tab) return false;
  handle(message, sender.tab.id).then(respond, () => respond(null));
  return true;
});
api.tabs.onRemoved.addListener((tab) => api.storage.session.remove(`tab${tab}`));
