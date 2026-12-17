export default {
  async fetch(request, env) {
    try {
      const response = await env.ASSETS.fetch(request);
      if (response.status >= 400) {
        const url = new URL(request.url);
        console.log(
          JSON.stringify({
            message: "asset request non-2xx",
            method: request.method,
            pathname: url.pathname,
            status: response.status,
          }),
        );
      }
      return response;
    } catch (error) {
      const url = new URL(request.url);
      console.error(
        JSON.stringify({
          message: "asset fetch failed",
          method: request.method,
          pathname: url.pathname,
          error: error instanceof Error ? error.message : String(error),
        }),
      );
      return new Response("Internal Server Error", { status: 500 });
    }
  },
};
