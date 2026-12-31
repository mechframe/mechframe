// The editor's Related posts (`dev plans/contracts/blog.md` §2; VybeSite's
// related_posts.py): up to three live posts, in the order shown under the post.
// Add a post opens the kit's `ItemPicker` (decision 0155) over the live ones;
// move one up, or remove it.
import { useState } from "react";

import { Button, ItemPicker, type ItemAsk } from "@/kernel";

import { LIST, api } from "../api";
import { MAX_RELATED, type RelatedPick } from "../editing";

export type RelatedPickerProps = {
  /** The post being edited, never a pick of its own; null for a new one. */
  self: string | null;
  value: readonly RelatedPick[];
  onChange: (next: RelatedPick[]) => void;
};

async function find({ q, cursor }: ItemAsk) {
  const { data } = await api.GET(LIST, { params: { query: { status: "published", ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without its posts.");
  return data;
}

export function RelatedPicker({ self, value, onChange }: RelatedPickerProps) {
  const [picking, setPicking] = useState(false);
  const full = value.length >= MAX_RELATED;
  return (
    <div className="mf-blog-related">
      {value.length ? (
        <ol className="mf-blog-related-list">
          {value.map((each, index) => (
            <li key={each.id}>
              <span className="mf-blog-related-title">{each.title}</span>
              <span className="mf-blog-related-actions">
                {index > 0 ? (
                  <Button
                    size="small"
                    aria-label={`Move ${each.title} up`}
                    onClick={() => {
                      const next = [...value];
                      next.splice(index - 1, 2, each, value[index - 1] as RelatedPick);
                      onChange(next);
                    }}
                  >
                    Up
                  </Button>
                ) : null}
                <Button
                  size="small"
                  aria-label={`Remove ${each.title}`}
                  onClick={() => {
                    onChange(value.filter((other) => other.id !== each.id));
                  }}
                >
                  Remove
                </Button>
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mf-field-hint">None yet. They show under the post, up to {MAX_RELATED}.</p>
      )}
      {full ? (
        <p className="mf-field-hint">That&rsquo;s {MAX_RELATED}, the most a post lists.</p>
      ) : (
        <div>
          <Button
            size="small"
            icon="plus"
            onClick={() => {
              setPicking(true);
            }}
          >
            Add a post
          </Button>
        </div>
      )}
      {picking ? (
        <ItemPicker
          title="Add a related post"
          kinds={[{ type: "blog.post", label: "Live posts" }]}
          queryKey={["get", LIST, "related"]}
          find={find}
          verb="Add"
          taken={(post) => value.some((each) => each.id === post.id)}
          leaveOut={(post) => post.id === self}
          full={full ? `That's ${String(MAX_RELATED)}, the most a post lists.` : null}
          onPick={(post) => {
            if (value.length < MAX_RELATED) onChange([...value, { id: post.id, title: post.title, slug: post.slug }]);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </div>
  );
}
