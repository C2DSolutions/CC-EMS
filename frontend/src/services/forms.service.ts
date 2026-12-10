// Permission slips and e-signature forms: the school builds and tracks them, parents read and sign them.
import api, { extractListData } from './api';

const base = '/auth/forms';

export type QuestionType = 'yes_no' | 'text' | 'choice';
export interface Question { id: string; label: string; type: QuestionType; options: string[]; required: boolean }

export interface FormTemplate {
  id: string; title: string; body: string; questions: Question[]; audience: 'everyone' | 'classes'; classes: string[];
  due_date: string | null; status: 'draft' | 'published' | 'archived'; version: number; published_at: string | null;
  counts: { total: number; signed: number; declined: number; pending: number };
  /** Protected topics the form asks about (PPRA). */
  ppra_topics?: string[];
}

/** The eight areas the federal PPRA protects: a survey that asks students about any of them needs advance notice and an opt-out. */
export const PPRA_TOPICS: { key: string; label: string }[] = [
  { key: 'political', label: 'Political affiliations or beliefs of the student or parents' },
  { key: 'mental', label: 'Mental or psychological problems of the student or family' },
  { key: 'sex', label: 'Sex behavior or attitudes' },
  { key: 'illegal', label: 'Illegal, anti-social, self-incriminating or demeaning behavior' },
  { key: 'appraisals', label: 'Critical appraisals of close family relationships' },
  { key: 'privileged', label: 'Legally recognised privileged relationships (lawyers, doctors, clergy)' },
  { key: 'religion', label: 'Religious practices, affiliations or beliefs' },
  { key: 'income', label: 'Income (other than to decide eligibility for a program)' },
];
export type TemplateInput = Partial<Pick<FormTemplate, 'title' | 'body' | 'questions' | 'audience' | 'classes' | 'due_date' | 'ppra_topics'>>;

export interface TrackerRow {
  id: string; student: string; student_name: string; class_name: string; status: 'pending' | 'signed' | 'declined';
  last_reminded_at: string | null; signed_at: string | null; signer_name: string;
}
export interface Tracker { template: string; due_date: string | null; counts: FormTemplate['counts']; rows: TrackerRow[] }

export interface MyForm {
  /** Protected survey topics (PPRA) the family is being asked about, as readable text. */
  ppra_topics?: string[];
  id: string; template: string; title: string; student: string; student_name: string; class_name: string;
  status: 'pending' | 'signed' | 'declined'; due_date: string | null; signed_at: string | null; signer_name: string;
  body?: string; questions?: Question[]; answers?: Record<string, string | boolean>;
}
export interface SignInput { signer_name: string; agree: boolean; decision: 'signed' | 'declined'; answers: Record<string, string | boolean> }

const forms = {
  async list(): Promise<FormTemplate[]> { return extractListData<FormTemplate>((await api.get(`${base}/templates/`)).data); },
  async create(body: TemplateInput): Promise<FormTemplate> { return (await api.post(`${base}/templates/`, body)).data; },
  async update(id: string, body: TemplateInput): Promise<FormTemplate> { return (await api.patch(`${base}/templates/${id}/`, body)).data; },
  async publish(id: string): Promise<FormTemplate> { return (await api.post(`${base}/templates/${id}/publish/`)).data; },
  async newVersion(id: string): Promise<FormTemplate> { return (await api.post(`${base}/templates/${id}/new_version/`)).data; },
  async archive(id: string): Promise<FormTemplate> { return (await api.post(`${base}/templates/${id}/archive/`)).data; },
  async tracker(id: string, status?: string): Promise<Tracker> { return (await api.get(`${base}/templates/${id}/tracker/`, { params: status ? { status } : {} })).data; },
  async remind(id: string): Promise<{ reminded: number; parents_told: number }> { return (await api.post(`${base}/templates/${id}/remind/`)).data; },
  /** The tracker as a CSV file the browser can save. */
  async exportCsv(id: string): Promise<Blob> { return (await api.get(`${base}/templates/${id}/export/`, { responseType: 'blob' })).data; },
  async classes(): Promise<Array<{ id: string; name: string }>> {
    return extractListData<{ id: string; name: string }>((await api.get('/auth/academics/classes/')).data).map((c) => ({ id: c.id, name: c.name }));
  },

  async mine(): Promise<MyForm[]> { return extractListData<MyForm>((await api.get(`${base}/my/`)).data); },
  async mineOne(id: string): Promise<MyForm> { return (await api.get(`${base}/my/${id}/`)).data; },
  async sign(id: string, body: SignInput): Promise<MyForm> { return (await api.post(`${base}/my/${id}/sign/`, body)).data; },
};

export default forms;
