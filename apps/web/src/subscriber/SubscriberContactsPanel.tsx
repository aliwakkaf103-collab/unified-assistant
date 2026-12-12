import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Button, Card, EmptyState } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { TagChips, TagEditor } from "./tags";

export type ContactRow = { id: string; name: string; email?: string | null; phone?: string | null; tags: string[] };

/** Build the search URL: text and tag are optional and combine with AND on the server. */
export function contactsSearchPath(q: string, tag: string): string {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  if (tag) params.set("tag", tag);
  params.set("limit", "200");
  return `/contacts/search?${params.toString()}`;
}

export function ContactList({
  contacts,
  editingId,
  onEdit,
  onSaveTags,
}: {
  contacts: ContactRow[];
  editingId: string | null;
  onEdit: (id: string | null) => void;
  onSaveTags: (id: string, tags: string[]) => Promise<void>;
}) {
  const { t } = useI18n();
  if (contacts.length === 0) return <EmptyState message={t("contactsEmpty")} />;
  return (
    <ul className="contacts-list">
      {contacts.map((c) => (
        <li key={c.id} className="contacts-item">
          <div className="contacts-main">
            <strong dir="auto">{c.name}</strong>
            {c.email ? <span dir="ltr" className="muted-text">{c.email}</span> : null}
            {c.phone ? <span dir="ltr" className="muted-text">{c.phone}</span> : null}
            <TagChips tags={c.tags} />
          </div>
          {editingId === c.id ? (
            <TagEditor idPrefix={`contact-${c.id}`} initial={c.tags} onSave={(tags) => onSaveTags(c.id, tags)} onCancel={() => onEdit(null)} />
          ) : (
            <Button variant="secondary" aria-label={`${t("contactsEditTags")}: ${c.name}`} onClick={() => onEdit(c.id)}>{t("contactsEditTags")}</Button>
          )}
        </li>
      ))}
    </ul>
  );
}

/** P20: contact list with text search and tag filter, tag editing, and a minimal add form. */
export function SubscriberContactsPanel() {
  const { t } = useI18n();
  const [contacts, setContacts] = useState<ContactRow[]>([]);
  const [tags, setTags] = useState<{ tag: string; count: number }[]>([]);
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  // Debounced searches can resolve out of order; only the latest load may apply.
  const loadSeqRef = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    try {
      const [list, tl] = await Promise.all([apiFetch<ApiList>(contactsSearchPath(q, tag)), apiFetch<ApiList>("/contacts/tags")]);
      if (seq !== loadSeqRef.current) return;
      setContacts((list.items || []) as unknown as ContactRow[]);
      setTags((tl.items || []) as unknown as { tag: string; count: number }[]);
      setError(null);
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      setError(friendlyError(err));
    }
  }, [q, tag]);

  useEffect(() => {
    const id = window.setTimeout(() => void load(), q ? 250 : 0);
    return () => window.clearTimeout(id);
  }, [load, q]);

  const saveTags = async (id: string, next: string[]) => {
    setError(null);
    try {
      await apiFetch(`/contacts/${encodeURIComponent(id)}/tags`, { method: "PUT", body: JSON.stringify({ tags: next }) });
      setEditingId(null);
      await load();
    } catch (err) {
      setError(friendlyError(err));
      throw err;
    }
  };

  return (
    <Card>
      {error && <p className="text-danger" role="alert">{error}</p>}
      <div className="contacts-filters">
        <input className="input" type="search" dir="auto" aria-label={t("contactsSearchLabel")} placeholder={t("contactsSearchPlaceholder")} value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" aria-label={t("contactsTagFilter")} value={tag} onChange={(e) => setTag(e.target.value)}>
          <option value="">{t("contactsAllTags")}</option>
          {tags.map((x) => (
            <option key={x.tag} value={x.tag}>{x.tag} ({x.count})</option>
          ))}
        </select>
      </div>
      <form
        className="contacts-filters"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!name.trim()) return;
          try {
            await apiFetch("/contacts", { method: "POST", body: JSON.stringify({ name: name.trim(), email: email.trim() || null }) });
            setName("");
            setEmail("");
            await load();
          } catch (err) {
            setError(friendlyError(err));
          }
        }}
      >
        <input className="input" dir="auto" aria-label={t("contactsAddName")} placeholder={t("contactsAddName")} value={name} onChange={(e) => setName(e.target.value)} />
        <input className="input" type="email" dir="ltr" aria-label={t("contactsAddEmail")} placeholder={t("contactsAddEmail")} value={email} onChange={(e) => setEmail(e.target.value)} />
        <Button type="submit" disabled={!name.trim()}>{t("contactsAdd")}</Button>
      </form>
      <ContactList contacts={contacts} editingId={editingId} onEdit={setEditingId} onSaveTags={saveTags} />
    </Card>
  );
}
