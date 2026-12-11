import { apiRequest } from "@/services/api/client";
import type {
  CreatorGallery,
  CreatorGalleryListResponse,
  GalleryProgress,
  PeopleListResponse,
  Person,
  PhotoListResponse,
  PublicGallery,
} from "@/types/api";

// --- Authenticated Creator APIs (JWT Required) ---

export function createGallery(
  token: string,
  payload: { source_folder_url: string; title?: string }
): Promise<CreatorGallery> {
  return apiRequest<CreatorGallery>("/api/galleries", {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function listMyGalleries(token: string, limit = 50, offset = 0): Promise<CreatorGalleryListResponse> {
  return apiRequest<CreatorGalleryListResponse>(`/api/my/galleries?limit=${limit}&offset=${offset}`, {
    method: "GET",
    token,
  });
}

export function retryGallery(token: string, galleryId: string): Promise<CreatorGallery> {
  return apiRequest<CreatorGallery>(`/api/galleries/${galleryId}/retry`, {
    method: "POST",
    token,
  });
}

export function deleteGallery(token: string, galleryId: string): Promise<void> {
  return apiRequest<void>(`/api/galleries/${galleryId}`, {
    method: "DELETE",
    token,
  });
}

// --- Public Visitor APIs (No Auth Required) ---

export function getPublicGallery(publicToken: string): Promise<PublicGallery> {
  return apiRequest<PublicGallery>(`/api/galleries/${publicToken}`);
}

export function getGalleryProgress(publicToken: string): Promise<GalleryProgress> {
  return apiRequest<GalleryProgress>(`/api/galleries/${publicToken}/progress`);
}

export function listGalleryPeople(publicToken: string, limit = 48, offset = 0): Promise<PeopleListResponse> {
  return apiRequest<PeopleListResponse>(
    `/api/galleries/${publicToken}/people?limit=${limit}&offset=${offset}`
  );
}

export function getGalleryPerson(publicToken: string, personId: string): Promise<Person> {
  return apiRequest<Person>(`/api/galleries/${publicToken}/people/${personId}`);
}

export function listPersonPhotos(
  publicToken: string,
  personId: string,
  limit = 48,
  offset = 0
): Promise<PhotoListResponse> {
  return apiRequest<PhotoListResponse>(
    `/api/galleries/${publicToken}/people/${personId}/photos?limit=${limit}&offset=${offset}`
  );
}

export function listAllGalleryPhotos(publicToken: string, limit = 48, offset = 0): Promise<PhotoListResponse> {
  return apiRequest<PhotoListResponse>(
    `/api/galleries/${publicToken}/photos?limit=${limit}&offset=${offset}`
  );
}
