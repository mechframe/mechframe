// An album in its editor, /admin/galleries/<id> (`dev plans/contracts/galleries.md`
// §2): its words, saved with Save, and its photos below, saved as they're changed.
import { useNavigate, useParams } from "react-router";

import { AdminPage, Card, LoadError } from "@/kernel";

import { ONE, useApiQuery } from "../api";
import { AlbumEditor } from "../components/AlbumEditor";
import { PhotosCard } from "../components/PhotosCard";
import "../galleries.css";

export default function AdminGallery() {
  const id = useParams().id ?? "";
  const navigate = useNavigate();
  const one = useApiQuery("get", ONE, { params: { path: { album_id: id } } });
  const title = one.data?.title ?? "Album";
  return (
    <AdminPage page={title} crumb={title} title={title}>
      {one.data ? (
        <div key={one.data.id} className="mf-galleries-stack">
          <Card title="The album">
            <AlbumEditor album={one.data} onDeleted={() => void navigate("/admin/galleries")} />
          </Card>
          <PhotosCard album={one.data} />
        </div>
      ) : one.error ? (
        <LoadError what="The album" error={one.error} onRetry={() => void one.refetch()} />
      ) : null}
    </AdminPage>
  );
}
