// An episode in its editor, /admin/episodes/<id> (`/new` for a new one), at an
// address of its own, so the kit's guard asks before a move loses edits.
import { useNavigate, useParams } from "react-router";

import { AdminPage, LoadError } from "@/kernel";

import { ONE, useApiQuery } from "../api";
import { EpisodeEditor } from "../components/EpisodeEditor";
import "../episodes.css";

const NEW = "new";

export default function AdminEpisode() {
  const id = useParams().id ?? "";
  const fresh = id === NEW;
  const navigate = useNavigate();
  const one = useApiQuery("get", ONE, { params: { path: { episode_id: id } } }, { enabled: !fresh });
  const title = fresh ? "New episode" : (one.data?.title ?? "Episode");
  return (
    <AdminPage page={title} crumb={title} title={title}>
      {one.error && !fresh ? (
        <LoadError what="The episode" error={one.error} onRetry={() => void one.refetch()} />
      ) : fresh || one.data ? (
        <EpisodeEditor
          key={fresh ? NEW : id}
          episode={fresh ? null : (one.data ?? null)}
          onSaved={(saved) => {
            if (fresh) void navigate(`/admin/episodes/${saved.id}`, { replace: true });
          }}
          onDeleted={() => void navigate("/admin/episodes")}
        />
      ) : null}
    </AdminPage>
  );
}
