import { useCallback } from "react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";

type ApiOptions = Omit<RequestInit, "headers"> & {
  headers?: HeadersInit;
};

export function useApi() {
  const { accessToken, refreshAccessToken } = useAuth();

  const request = useCallback(
    (endpoint: string, options: ApiOptions = {}): Promise<Response> => {
      return apiRequest(endpoint, {
        ...options,
        accessToken,
        refreshAccessToken,
      });
    },
    [accessToken, refreshAccessToken],
  );

  return { request };
}
