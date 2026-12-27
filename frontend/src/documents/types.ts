export type Tag = {
  id: number;
  name: string;
  color: string;
  documents?: number;
  articles?: number;
};

export type Status = "waiting" | "processing" | "done" | "error";

export type Summary = {
  id: number;
  title: string;
  number: string;
  created_at: number;
  updated_at: number;
  deleted_at: number | null;
  version_id: number;
  version_count: number;
  status: Status;
  error: string;
  pages: number;
  pages_done: number;
  issue_date: string;
  pinned: boolean;
  tags: Tag[];
};

export type Version = {
  id: number;
  filename: string;
  size: number;
  issue_date: string;
  status: Status;
  error: string;
  pages: number;
  pages_done: number;
  created_at: number;
  uploaded_by: string;
  /** Neue Ausgabe, die noch nicht ersetzt hat. */
  pending: boolean;
};

export type ArticleRef = { id: number; title: string };

export type Document = Summary & {
  description: string;
  versions: Version[];
  backlinks: ArticleRef[];
};

export const base = (documentId: number, versionId: number) =>
  `/api/documents/${documentId}/versions/${versionId}`;

export function busy(status: Status): boolean {
  return status === "waiting" || status === "processing";
}
