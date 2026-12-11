"use client";

import Link from "next/link";
import { UserRound } from "lucide-react";
import { resolveApiAssetUrl } from "@/services/api/client";
import type { Person } from "@/types/api";

export function PeopleGrid({ people, publicToken }: { people: Person[]; publicToken: string }) {
  if (people.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
        <UserRound className="mx-auto h-10 w-10 text-slate-300" />
        <h3 className="mt-3 text-base font-semibold text-slate-900">No faces detected yet</h3>
        <p className="mt-1 text-sm text-slate-500">
          You can still browse every imported photograph in the All Photos tab.
        </p>
        <Link
          href={`/g/${publicToken}/photos`}
          className="mt-4 inline-flex items-center rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          Browse All Photos
        </Link>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
      {people.map((person, index) => (
        <Link
          key={person.id}
          href={`/g/${publicToken}/people/${person.id}`}
          className="group overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs transition hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-md"
        >
          <div className="aspect-square w-full overflow-hidden bg-slate-100">
            <img
              src={resolveApiAssetUrl(person.thumbnail_url)}
              alt={person.display_name || `Person ${index + 1}`}
              loading="lazy"
              className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
            />
          </div>
          <div className="p-3">
            <p className="truncate text-sm font-semibold text-slate-900">
              {person.display_name || `Person ${index + 1}`}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              {person.photo_count} {person.photo_count === 1 ? "photo" : "photos"}
            </p>
          </div>
        </Link>
      ))}
    </div>
  );
}
