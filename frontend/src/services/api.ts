const API_URL = (import.meta.env.VITE_API_URL || "/api").replace(/\/+$/, "");
type RefreshFunction = () => Promise<string | null>;

type ApiOptions = RequestInit & {
  accessToken: string | null;
  refreshAccessToken: RefreshFunction;
};

function buildUrl(endpoint: string): string {
  return `${API_URL}/${endpoint.replace(/^\/+/, "")}`;
}

function buildHeaders(
  headers: HeadersInit | undefined,
  body: BodyInit | null | undefined,
): Headers {
  const requestHeaders = new Headers(headers);

  const isFormData =
    typeof FormData !== "undefined" && body instanceof FormData;

  const isUrlSearchParams =
    typeof URLSearchParams !== "undefined" && body instanceof URLSearchParams;

  const isBlob = typeof Blob !== "undefined" && body instanceof Blob;

  if (
    body &&
    !isFormData &&
    !isUrlSearchParams &&
    !isBlob &&
    !requestHeaders.has("Content-Type")
  ) {
    requestHeaders.set("Content-Type", "application/json");
  }

  return requestHeaders;
}

export async function apiRequest(
  endpoint: string,
  options: ApiOptions,
): Promise<Response> {
  const { accessToken, refreshAccessToken, headers, ...requestOptions } =
    options;

  const url = buildUrl(endpoint);

  const makeRequest = (token: string | null): Promise<Response> => {
    const requestHeaders = buildHeaders(headers, requestOptions.body);

    if (token) {
      requestHeaders.set("Authorization", `Bearer ${token}`);
    } else {
      requestHeaders.delete("Authorization");
    }

    return fetch(url, {
      ...requestOptions,
      headers: requestHeaders,
      credentials: "include",
    });
  };

  let response = await makeRequest(accessToken);

  if (response.status !== 401) {
    return response;
  }

  const newAccessToken = await refreshAccessToken();

  if (!newAccessToken) {
    return response;
  }

  response = await makeRequest(newAccessToken);

  return response;
}
