// Talks to the Python server.

export class ApiError extends Error {
  constructor(status, detail) {
    super(`${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function call(method, path, body) {
  const init = { method };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { "Content-Type": "application/json" };
  }
  let response;
  try {
    response = await fetch(`/api/${path}`, init);
  } catch {
    throw new ApiError(0, "offline");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, data.detail);
  return data;
}

export const api = {
  state: () => call("GET", "state"),
  reset: () => call("POST", "reset"),
  list: () => call("GET", "requests"),
  get: (id) => call("GET", `requests/${id}`),
  addText: (text, channel) => call("POST", "requests", { text, channel }),
  addPdf: (file) => {
    const form = new FormData();
    form.append("file", file);
    return call("POST", "requests/pdf", form);
  },
  read: (id) => call("POST", `requests/${id}/read`),
  manual: (id) => call("POST", `requests/${id}/manual`),
  saveDraft: (id, draft) => call("PUT", `requests/${id}/draft`, draft),
  approve: (id) => call("POST", `requests/${id}/approve`),
  reopen: (id) => call("POST", `requests/${id}/reopen`),
  prices: () => call("GET", "pricelist"),
  savePrices: (list) => call("PUT", "pricelist", list),
  originalUrl: (request) => `/api/requests/${request.id}/original.pdf`,
  async downloadQuote(request) {
    const a = document.createElement("a");
    a.href = `/api/requests/${request.id}/offerte.pdf`;
    a.download = `offerte-${request.approved.number}.pdf`;
    a.click();
  },
};
