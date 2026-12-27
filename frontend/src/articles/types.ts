import type { ArticleRef, Tag } from "../documents/types";

export type ArticleSummary = {
  id: number;
  parent_id: number | null;
  title: string;
  published: boolean;
  updated_at: number;
  deleted_at: number | null;
};

export type ArticleData = {
  id: number;
  parent_id: number | null;
  title: string;
  body: string;
  published_at: number | null;
  updated_at: number;
  updated_by: string;
  deleted_at: number | null;
  tags: Tag[];
  backlinks: ArticleRef[];
  children: ArticleRef[];
  draft_title?: string;
  draft_body?: string;
  seq?: number;
  changed?: boolean;
};
