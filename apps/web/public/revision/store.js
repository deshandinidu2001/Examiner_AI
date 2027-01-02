const ownerKey = "examiner.offline.owner";
let database;

export function activeOwner() {
  try { return localStorage.getItem(ownerKey) ?? ""; }
  catch { return ""; }
}

export function setOfflineOwner(owner) {
  try {
    if (owner) localStorage.setItem(ownerKey, String(owner));
    else localStorage.removeItem(ownerKey);
  } catch { /* Storage can be disabled in the browser. */ }
}

function open() {
  if (!database) {
    database = new Promise((resolve, reject) => {
      const request = indexedDB.open("examiner-revision", 1);
      request.onupgradeneeded = () => {
        for (const name of ["packs", "queue"]) {
          const store = request.result.createObjectStore(name, { keyPath: "id" });
          store.createIndex("owner", "owner");
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    }).catch(error => { database = undefined; throw error; });
  }
  return database;
}

async function operation(name, mode, run) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(name, mode);
    const action = run(tx.objectStore(name));
    tx.oncomplete = () => resolve(action.result);
    tx.onabort = () => reject(tx.error);
  });
}

export function saveOfflinePack(pack) {
  return operation("packs", "readwrite", store => store.put({ ...pack, owner: String(pack.owner) }));
}

export function savedPacks(owner) {
  return operation("packs", "readonly", store => store.index("owner").getAll(owner));
}

export function removePack(id) {
  return operation("packs", "readwrite", store => store.delete(id));
}

export function pendingResults(owner) {
  return operation("queue", "readonly", store => store.index("owner").getAll(owner));
}

export function saveResult(value) {
  return operation("queue", "readwrite", store => store.put(value));
}

export async function syncResults(owner, send) {
  let count = 0;
  let expired = 0;
  for (const item of await pendingResults(owner)) {
    if (activeOwner() !== owner) break;
    const response = await send({ pack_id: item.pack_id, attempt_id: item.id, choices: item.choices });
    if (response.status === 410) {
      await operation("queue", "readwrite", store => store.delete(item.id));
      expired += 1;
      continue;
    }
    if (!response.ok) throw new Error(String(response.status));
    await operation("queue", "readwrite", store => store.delete(item.id));
    count += 1;
  }
  return { count, expired };
}

export async function refreshCookie() {
  const send = () => fetch("/api/auth/refresh", { method: "POST" });
  return navigator.locks ? navigator.locks.request("examiner-auth-refresh", send) : send();
}
