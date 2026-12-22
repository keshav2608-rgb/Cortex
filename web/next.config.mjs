const origin = process.env.API_ORIGIN || "http://127.0.0.1:8000";
export default {
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: origin + "/api/v1/:path*" },
    ];
  },
};
