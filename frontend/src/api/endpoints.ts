import { api } from "./client";
import type {
  CRM,
  Certificate,
  Instrument,
  Session,
  UncertaintyBudget,
  User,
  WorkflowState,
} from "../types";

// ----- Auth -----
export const login = async (username: string, password: string) => {
  const fd = new FormData();
  fd.append("username", username);
  fd.append("password", password);
  const { data } = await api.post("/auth/login", fd);
  return data as { access_token: string; role: string; user_id: string; full_name: string };
};
export const me = async () => (await api.get<User>("/auth/me")).data;
export const createUser = async (payload: any) => (await api.post<User>("/auth/users", payload)).data;

// ----- Instruments -----
export const listInstruments = async () =>
  (await api.get<Instrument[]>("/instruments")).data;
export const createInstrument = async (p: any) =>
  (await api.post<Instrument>("/instruments", p)).data;

// ----- CRM -----
export const listCRM = async (onlyValid = true) =>
  (await api.get<CRM[]>(`/crm?only_valid=${onlyValid}`)).data;
export const createCRM = async (p: any) => (await api.post<CRM>("/crm", p)).data;

// ----- Sessions -----
export const listSessions = async (state?: WorkflowState) =>
  (await api.get<Session[]>(`/sessions${state ? `?state=${state}` : ""}`)).data;
export const createSession = async (p: any) => (await api.post<Session>("/sessions", p)).data;
export const getSession = async (id: string) => (await api.get<Session>(`/sessions/${id}`)).data;
export const selectCRMForSession = async (id: string, crm_id: string) =>
  (await api.post<Session>(`/sessions/${id}/crm`, { crm_id })).data;
export const uploadImage = async (id: string, file: File) => {
  const fd = new FormData();
  fd.append("file", file);
  return (await api.post<Session>(`/sessions/${id}/images`, fd)).data;
};
export const submitMeasurements = async (
  id: string,
  payload: { x: { axis: "X"; measured_values_nm: number[] }; y: { axis: "Y"; measured_values_nm: number[] } },
) => (await api.post<Session>(`/sessions/${id}/measurements`, payload)).data;
export const calculateUncertainty = async (
  id: string,
  payload: {
    u_distortion_nm: number;
    u_drift_nm: number;
    u_stage_nm: number;
    u_repeatability_extra_nm: number;
    extra_contributions?: any[];
  },
) => (await api.post<UncertaintyBudget[]>(`/sessions/${id}/uncertainty`, payload)).data;
export const getUncertainty = async (id: string) =>
  (await api.get<UncertaintyBudget[]>(`/sessions/${id}/uncertainty`)).data;
export const assignSupervisor = async (id: string, supervisor_id: string) =>
  (await api.post<Session>(`/sessions/${id}/supervisor`, { supervisor_id })).data;
export const issueCertificate = async (id: string) =>
  (await api.post<Certificate>(`/sessions/${id}/certificate`)).data;
export const raiseNCR = async (id: string, description: string) =>
  (await api.post<Session>(`/sessions/${id}/ncr`, { description })).data;
