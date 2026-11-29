/*
 * api.js
 * ------
 * Every call to the backend goes through here.
 * The operator access key is kept only for this browser tab (sessionStorage)
 * and sent in the X-API-Key header. It is never written into the code.
 */
const KEY_NAME = "devl_operator_key";

const Auth = {
  get key() {
    try { return sessionStorage.getItem(KEY_NAME); } catch (e) { return null; }
  },
  save(key) {
    try { sessionStorage.setItem(KEY_NAME, key); } catch (e) { /* private mode */ }
  },
  clear() {
    try { sessionStorage.removeItem(KEY_NAME); } catch (e) { /* ignore */ }
  },
};

class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

/** Turn FastAPI error details into one readable sentence. */
function errorText(body, status) {
  if (body && typeof body.detail === "string") return body.detail;
  if (body && Array.isArray(body.detail)) {
    return body.detail.map(d => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join(", ");
  }
  return `Request failed (${status})`;
}

/** Build a URL with query parameters, skipping empty ones. */
function buildUrl(path, params = {}) {
  const url = new URL(window.API_BASE + path);
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, v);
  });
  return url.toString();
}

async function request(method, path, { params, body, form, asText } = {}) {
  const headers = {};
  if (Auth.key) headers["X-API-Key"] = Auth.key;
  let payload;
  if (form) payload = form;                          // file upload (browser sets the header)
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }

  let response;
  try {
    response = await fetch(buildUrl(path, params), { method, headers, body: payload });
  } catch (e) {
    throw new ApiError("Cannot reach the station server. It may be starting up, please try again in a minute.", 0);
  }
  if (response.status === 401) {
    Auth.clear();
    window.dispatchEvent(new Event("signed-out"));
  }
  if (!response.ok) {
    let data = null;
    try { data = await response.json(); } catch (e) { /* not JSON */ }
    throw new ApiError(errorText(data, response.status), response.status);
  }
  return asText ? response.text() : response.json();
}

const api = {
  get: (path, params) => request("GET", path, { params }),
  getText: (path) => request("GET", path, { asText: true }),
  post: (path, body) => request("POST", path, { body }),
  put: (path, body) => request("PUT", path, { body }),
  upload: (path, form) => request("POST", path, { form }),
  url: (path, params) => buildUrl(path, params),
};
