export type GalleryStatus =
  | "CREATED"
  | "SCANNING"
  | "DOWNLOADING"
  | "IMPORTING"
  | "PROCESSING"
  | "READY"
  | "FAILED"
  | "DELETED";

export interface User {
  id: string;
  email: string;
  name: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface CreatorGallery {
  id: string;
  public_token: string;
  title: string | null;
  source_folder_url: string;
  status: GalleryStatus;
  total_files: number;
  downloaded_files: number;
  imported_files: number;
  processed_files: number;
  failed_files: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreatorGalleryListResponse {
  items: CreatorGallery[];
  total: number;
  limit: number;
  offset: number;
}

export interface PublicGallery {
  public_token: string;
  title: string | null;
  status: GalleryStatus;
  total_files: number;
  downloaded_files: number;
  imported_files: number;
  processed_files: number;
  failed_files: number;
  people_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface PhotoErrorSample {
  filename: string;
  error_message: string;
}

export interface GalleryProgress {
  public_token: string;
  status: GalleryStatus;
  total_files: number;
  downloaded_files: number;
  imported_files: number;
  processed_files: number;
  failed_files: number;
  error_message: string | null;
  recent_errors: PhotoErrorSample[];
}

export interface Person {
  id: string;
  display_name: string | null;
  photo_count: number;
  thumbnail_url: string;
}

export interface PeopleListResponse {
  items: Person[];
  total: number;
  limit: number;
  offset: number;
}

export interface Photo {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size: number | null;
  width: number | null;
  height: number | null;
  taken_at: string | null;
  thumbnail_url: string;
  original_url: string;
  download_url: string;
}

export interface PhotoListResponse {
  items: Photo[];
  total: number;
  limit: number;
  offset: number;
}
