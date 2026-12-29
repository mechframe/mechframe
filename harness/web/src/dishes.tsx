// The list of dishes and a dish's page, as a site draws its own (`dev plans/contracts/dishes.md`
// §2 and §4): dishes brings the reads and the draft's mark, and no page. Plain words and pictures
// on the kernel's own styles, at the addresses a site gives them, so the end-to-end spec opens the
// page the sitemap, a preview and the admin's links name. How a site draws them is its own.
import { useParams } from "react-router";

import { LoadError, Seo } from "@/kernel";
import { DISHES, DraftNote, dishPath, useDish, useDishes } from "@/modules/dishes/public";
import { Picture } from "@/modules/media/public";

import "./dishes.css";

export function DishList() {
  const { data, error, refetch } = useDishes();
  if (error) return <LoadError what="The dishes" error={error} onRetry={() => void refetch()} />;
  if (!data) return <p role="status">Reading the dishes…</p>;
  return (
    <section className="dishes">
      <Seo title="Dishes" path={DISHES} />
      <h1>Dishes</h1>
      <ul>
        {data.items.map((dish) => (
          <li key={dish.id}>
            <a href={dish.path}>{dish.name}</a>
            {dish.tagline ? <p>{dish.tagline}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function DishPage() {
  const slug = useParams().slug ?? "";
  const { data, error, isPending, refetch } = useDish(slug);
  if (isPending) return <p role="status">Reading the dish…</p>;
  if (!data) {
    if (error?.status === 404) {
      return (
        <>
          <Seo title="No such dish" noindex />
          <h1>There&rsquo;s no such dish</h1>
        </>
      );
    }
    return <LoadError what="The dish" error={error} onRetry={refetch} />;
  }
  return (
    <article className="dishes">
      <Seo title={data.name} description={data.summary} path={dishPath(data.slug)} image={data.picture?.url ?? ""} noindex={data.draft} />
      <DraftNote dish={data} />
      <h1>{data.name}</h1>
      {data.tagline ? <p>{data.tagline}</p> : null}
      {data.picture ? (
        <span className="dishes-picture">
          <Picture image={data.picture} sizes="(min-width: 40rem) 30rem, 100vw" loading="eager" />
          {data.picture.blink ? <Picture image={{ ...data.picture.blink, decorative: true }} className="dishes-blink" loading="eager" /> : null}
        </span>
      ) : null}
      {data.summary ? <p>{data.summary}</p> : null}
      {data.parts.length ? (
        <>
          <h2>What&rsquo;s in it</h2>
          <ul>
            {data.parts.map((part, index) => (
              <li key={index}>{part.job ? `${part.name}: ${part.job}` : part.name}</li>
            ))}
          </ul>
        </>
      ) : null}
      {data.versions.length ? (
        <>
          <h2>Versions</h2>
          <ul>
            {data.versions.map((version) => (
              <li key={version.id}>{version.change ? `${version.name}: ${version.change}` : version.name}</li>
            ))}
          </ul>
        </>
      ) : null}
      {data.allergens ? (
        <>
          <h2>Allergens</h2>
          <p>{data.allergens}</p>
        </>
      ) : null}
    </article>
  );
}
