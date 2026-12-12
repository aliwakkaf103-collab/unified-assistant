// Client-side checks for the project forms, mirroring the API rules so the
// user sees a localized message instead of a raw 422.
export type ProjectFormError = "projectNameRequired" | "projectKeyInvalid" | null;

export function projectFormError(name: string, key?: string): ProjectFormError {
  if (!name.trim()) return "projectNameRequired";
  if (key !== undefined && !/^[a-z0-9_-]{2,64}$/.test(key.trim().toLowerCase())) return "projectKeyInvalid";
  return null;
}
