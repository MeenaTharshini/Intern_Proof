
const BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  "http://127.0.0.1:8000/api"
).replace(/\/+$/, "");

export type ApiOptions = RequestInit & {
  responseType?: "json" | "blob" | "text";
};

export type SessionUser = {
  id?: string;
  name: string;
  email: string;
  role: string;
  organisation?: string;
};

export type SessionResponse = {
  access_token: string;
  token_type?: string;
  user: SessionUser;
};

export function token(): string {
  try {
    return localStorage.getItem("ip_token") || "";
  } catch {
    return "";
  }
}

export function getStoredUser(): SessionUser | null {
  try {
    const value = localStorage.getItem("ip_user");
    return value ? JSON.parse(value) : null;
  } catch {
    return null;
  }
}

export function setSession(data: SessionResponse): void {
  if (!data?.access_token || !data?.user) {
    throw new Error("Invalid authentication response from server.");
  }

  try {
    localStorage.setItem("ip_token", data.access_token);
    localStorage.setItem("ip_user", JSON.stringify(data.user));
  } catch {
    throw new Error("Could not save your session in this browser.");
  }
}

export function clearSession(): void {
  try {
    localStorage.removeItem("ip_token");
    localStorage.removeItem("ip_user");
  } catch {
    // The application can still continue without a stored session.
  }
}

function isFormData(value: unknown): value is FormData {
  return typeof FormData !== "undefined" && value instanceof FormData;
}

function isBodyInit(value: unknown): value is BodyInit {
  return (
    typeof value === "string" ||
    (typeof FormData !== "undefined" && value instanceof FormData) ||
    (typeof Blob !== "undefined" && value instanceof Blob) ||
    (typeof URLSearchParams !== "undefined" &&
      value instanceof URLSearchParams) ||
    (typeof ArrayBuffer !== "undefined" && value instanceof ArrayBuffer)
  );
}

function buildHeaders(
  options: RequestInit,
  includeAuthorization = true
): Headers {
  const headers = new Headers(options.headers || {});

  if (
    options.body !== undefined &&
    typeof options.body === "string" &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  if (isFormData(options.body)) {
    // The browser must set the multipart boundary itself.
    headers.delete("Content-Type");
  }

  if (includeAuthorization && token()) {
    headers.set("Authorization", `Bearer ${token()}`);
  }

  headers.set("Accept", headers.get("Accept") || "application/json");

  return headers;
}

async function readError(response: Response): Promise<string> {
  const fallback = `Request failed (${response.status})`;

  try {
    const contentType = response.headers.get("content-type") || "";

    if (contentType.includes("application/json")) {
      const data = await response.json();

      if (typeof data.detail === "string") {
        return data.detail;
      }

      if (Array.isArray(data.detail)) {
        return data.detail
          .map((item: any) => {
            const location = Array.isArray(item.loc)
              ? item.loc.join(".")
              : "";

            return location
              ? `${location}: ${item.msg || "Invalid value"}`
              : item.msg || "Invalid input";
          })
          .join("\n");
      }

      if (typeof data.message === "string") {
        return data.message;
      }

      if (typeof data.error === "string") {
        return data.error;
      }
    }

    const text = await response.text();

    return text?.trim() || fallback;
  } catch {
    return fallback;
  }
}

function notifyUnauthorized(path: string): void {
  const isAuthenticationRequest =
    path.includes("/auth/login") ||
    path.includes("/auth/register");

  if (!isAuthenticationRequest && token()) {
    window.dispatchEvent(
      new CustomEvent("internproof:unauthorized")
    );
  }
}

export async function api<T = any>(
  path: string,
  options: ApiOptions = {}
): Promise<T> {
  const {
    responseType = "json",
    ...requestOptions
  } = options;

  const normalizedPath = path.startsWith("/")
    ? path
    : `/${path}`;

  const response = await fetch(
    `${BASE_URL}${normalizedPath}`,
    {
      ...requestOptions,
      headers: buildHeaders(requestOptions),
    }
  );

  if (response.status === 401) {
    notifyUnauthorized(normalizedPath);
  }

  if (!response.ok) {
    throw new Error(await readError(response));
  }

  if (response.status === 204) {
    return undefined as T;
  }

  if (responseType === "blob") {
    return (await response.blob()) as T;
  }

  if (responseType === "text") {
    return (await response.text()) as T;
  }

  const contentType = response.headers.get("content-type") || "";

  if (
    contentType.includes("application/pdf") ||
    contentType.includes("application/octet-stream")
  ) {
    return (await response.blob()) as T;
  }

  if (!contentType.includes("application/json")) {
    const text = await response.text();

    if (!text.trim()) {
      return undefined as T;
    }

    try {
      return JSON.parse(text) as T;
    } catch {
      return text as T;
    }
  }

  return (await response.json()) as T;
}

export async function uploadFile<T = any>(
  path: string,
  file: File
): Promise<T> {
  if (!(file instanceof File)) {
    throw new Error("Please select a valid file.");
  }

  const form = new FormData();
  form.append("file", file);

  return api<T>(path, {
    method: "POST",
    body: form,
  });
}

export async function downloadFile(
  path: string,
  filename: string
): Promise<void> {
  const blob = await api<Blob>(path, {
    method: "GET",
    responseType: "blob",
  });

  if (!(blob instanceof Blob) || blob.size === 0) {
    throw new Error("The server returned an empty file.");
  }

  const url = URL.createObjectURL(blob);

  try {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;

    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  }
}
