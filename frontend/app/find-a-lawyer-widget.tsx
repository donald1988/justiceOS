"use client";

import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Search } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { Jurisdiction, PracticeArea, ProfessionalType } from "@/lib/types";

/** The home page's anonymous "find a lawyer" search — state, category, and specialization,
 * same filters as the full /directory page. Submitting just deep-links there with the
 * choices pre-applied; no account needed to research. */
export default function FindALawyerWidget() {
  const router = useRouter();
  const [state, setState] = useState("");
  const [category, setCategory] = useState("");
  const [specialization, setSpecialization] = useState("");

  const jurisdictionsQuery = useQuery({
    queryKey: ["public-jurisdictions"],
    queryFn: () => apiRequest<Jurisdiction[]>("/api/v1/jurisdictions/"),
  });
  const typesQuery = useQuery({
    queryKey: ["public-professional-types"],
    queryFn: () => apiRequest<ProfessionalType[]>("/api/v1/professionals/types/"),
  });
  const areasQuery = useQuery({
    queryKey: ["public-practice-areas"],
    queryFn: () => apiRequest<PracticeArea[]>("/api/v1/professionals/practice-areas/"),
  });
  const states = jurisdictionsQuery.data?.filter((j) => j.parent && j.code !== "US-FED") ?? [];

  function handleSearch(event: React.FormEvent) {
    event.preventDefault();
    const params = new URLSearchParams();
    if (state) params.set("state", state);
    if (category) params.set("category", category);
    if (specialization) params.set("specialization", specialization);
    const search = params.toString();
    router.push(`/directory${search ? `?${search}` : ""}`);
  }

  return (
    <form className="inline-form home-search" onSubmit={handleSearch}>
      <select className="text-input" onChange={(event) => setState(event.target.value)} value={state}>
        <option value="">Any state</option>
        {states.map((item) => (
          <option key={item.id} value={item.code}>
            {item.display_name}
          </option>
        ))}
      </select>
      <select
        className="text-input"
        onChange={(event) => setCategory(event.target.value)}
        value={category}
      >
        <option value="">Any category</option>
        {typesQuery.data?.map((type) => (
          <option key={type.id} value={type.code}>
            {type.display_name}
          </option>
        ))}
      </select>
      <select
        className="text-input"
        onChange={(event) => setSpecialization(event.target.value)}
        value={specialization}
      >
        <option value="">Any specialization</option>
        {areasQuery.data?.map((area) => (
          <option key={area.id} value={area.code}>
            {area.display_name}
          </option>
        ))}
      </select>
      <button className="new-button" type="submit">
        <Search size={16} aria-hidden="true" /> Find a lawyer
      </button>
    </form>
  );
}
