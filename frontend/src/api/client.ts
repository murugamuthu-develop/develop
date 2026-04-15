import axios from "axios";

const baseURL = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://localhost:8000";

export const api = axios.create({ baseURL });

api.interceptors.request.use((cfg) => {
  const t = localStorage.getItem("fesem_token");
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err?.response?.status === 401) {
      localStorage.removeItem("fesem_token");
      localStorage.removeItem("fesem_user");
      if (location.pathname !== "/login") location.href = "/login";
    }
    return Promise.reject(err);
  },
);
