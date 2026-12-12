interface Env {
  VITE_POSTHOG_PROJECT_TOKEN?: string;
  VITE_POSTHOG_HOST?: string;
}

export async function onRequest(context: { env: Env }): Promise<Response> {
  const projectToken = context.env.VITE_POSTHOG_PROJECT_TOKEN?.trim() || "";
  const host = context.env.VITE_POSTHOG_HOST?.trim() || "https://us.i.posthog.com";
  return Response.json(
    {
      enabled: Boolean(projectToken),
      projectToken: projectToken || null,
      host,
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}
