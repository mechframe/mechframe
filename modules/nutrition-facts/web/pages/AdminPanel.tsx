// A panel in its editor, /admin/nutrition-facts/<id>, at an address of its own,
// so the kit's guard asks before a move loses edits.
import { useNavigate, useParams } from "react-router";

import { AdminPage, LoadError, useSession } from "@/kernel";

import { ADMIN, MANAGE, NUTRIENTS, ONE, PUBLISH, aboutWords, useApiQuery } from "../api";
import { PanelEditor } from "../components/PanelEditor";
import "../nutrition.css";

export default function AdminPanel() {
  const id = useParams().id ?? "";
  const navigate = useNavigate();
  const session = useSession();
  const can = (key: string) => session.status === "signed-in" && session.can(key);
  const one = useApiQuery("get", ONE, { params: { path: { panel_id: id } } });
  const nutrients = useApiQuery("get", NUTRIENTS);
  const title = one.data ? aboutWords(one.data.about) : "Nutrition panel";
  return (
    <AdminPage page={`${title}: nutrition`} crumb={title} title={title} lead={one.data?.about.line || undefined}>
      {one.error ? (
        <LoadError what="The panel" error={one.error} onRetry={() => void one.refetch()} />
      ) : nutrients.error ? (
        <LoadError what="The nutrients" error={nutrients.error} onRetry={() => void nutrients.refetch()} />
      ) : one.data && nutrients.data ? (
        <PanelEditor key={id} panel={one.data} nutrients={nutrients.data.items} manages={can(MANAGE)} publishes={can(PUBLISH)} onDeleted={() => void navigate(ADMIN)} />
      ) : null}
    </AdminPage>
  );
}
