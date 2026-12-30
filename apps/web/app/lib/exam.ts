import { api } from "./api";

export type ExamMode = "mcq" | "essay" | "full";
export type TimerRule = "lock_and_advance" | "warn_only";
export type Paper = {
  booklet?: boolean;
  whole_booklet?: boolean;
  id: number;
  year: number;
  document_id: number;
  subject_id: number;
  type: "mcq" | "essay";
  status: string | null;
  duration_minutes: number;
  available_questions: number;
};
export type Topic = {
  id: number;
  name: string;
  available_questions?: number | null;
  paper_years?: { year: number; available_questions: number }[];
};
export type PaperRegion = { left: number; top: number; right: number; bottom: number };
export type QuizItem = {
  source_pdf_page?: number | null;
  source_document_id?: number | null;
  source_year?: number | null;
  source_regions?: PaperRegion[] | null;
  transcription_html?: string | null;
  topic_name?: string | null;
  id: number;
  number: number;
  part: string;
  position: number;
  type: "mcq" | "essay" | "structured";
  source: "past_paper" | "generated";
  text: string | null;
  marks: string;
  options: { id: number; position?: number; label: string; text: string }[];
  selected_option_id: number | null;
  answer_text: string | null;
  flagged: boolean;
  locked: boolean;
  question_deadline_at: string | null;
  time_spent: number;
};
export type Booklet = {
  section?: "part_ii" | "written" | "whole";
  subject: string;
  start_page: number;
  scheme_start: number;
  count: number;
  pages: Record<number, number>;
  maps: number[];
  review?: {
    note: string;
    questions: { number: number; scheme_page: number; awarded: number; possible: number; feedback: string }[];
  } | null;
};
export type EssayQuestion = { number: number; labels: string[]; html: string };
export type ExamView = {
  booklet?: Booklet | null;
  paper?: { document_id: number; year: number; expected_questions: number | null } | null;
  id: number;
  mode: ExamMode;
  status: "active" | "submitted" | "expired";
  timer_mode: "total_only" | "per_question";
  on_expiry: TimerRule | null;
  current_position: number;
  started_at: string;
  deadline_at: string;
  server_now: string;
  question_warning: boolean;
  questions: QuizItem[];
};
export type ExamResult = {
  activity?: string; lesson_id?: number;
  subject_id?:number; slug?:string; subject_en?:string; subject_si?:string;
  mode?:ExamMode;year?:number;paper_id?:number;elapsed?:number;
  booklet?: Booklet | null;
  session_id?: number;
  attempt_id: number;
  earned_marks: string;
  possible_marks: string;
  pending: boolean;
  questions: {
    previous_awarded?: string | null;
    flagged?:boolean;number?:number;year?:number;chosen?:number;accepted?:number[];
    explanation?:string;reference?:TextbookReference; self_review?: string[];
    question_id?: number;
    position: number;
    awarded: string | null;
    possible: string;
    time_spent: number;
    selected_option_id: number | null;
    correct_option_id: number | null;
    correct_option_ids?: number[];
    feedback?: { essay?: EssayFeedback };
  }[];
  topics: { topic_id: number; awarded: string; possible: string }[];
};

export type TextbookReference = {
  question?: { number: number; regions?: PaperRegion[] | null };
  bookletSession?: number;
  document_id: number;
  book: string;
  pdf_page: number;
  printed_page?: string | null;
  quote?: string | null;
  chapter?: string | null;
  section?: string | null;
  kind?: "textbook" | "paper";
};

export type McqReview = {
  correct_options: QuizItem["options"];
  location: (TextbookReference & { match: "answer" | "topic"; topic: string }) | null;
  paper: Pick<TextbookReference, "document_id" | "pdf_page"> | null;
  topic?: string | null;
  lookup_failed?: boolean;
};

export type GeneratedQuestion = TextbookReference & { question_id: number };

export type EssayFeedback = {
  model_answer: string;
  points: {
    position: number;
    text: string;
    awarded: string;
    possible: string;
    evidence: string | null;
    location: TextbookReference | null;
  }[];
};

export async function examRequest<T>(path: string, method = "GET", data?: object): Promise<T> {
  const response = await api(path, {
    method,
    headers: data ? { "Content-Type": "application/json" } : undefined,
    body: data ? JSON.stringify(data) : undefined,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(typeof body?.detail === "string" ? body.detail : String(response.status));
  }
  return await response.json() as T;
}

export function timerLabel(seconds: number): string {
  const remaining = Math.max(0, seconds);
  return `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`;
}
