/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // NEXT_OUTPUT=export builds plain static files (used by the single-server Docker image).
  ...(process.env.NEXT_OUTPUT === "export" ? { output: "export", trailingSlash: true, images: { unoptimized: true } } : {}),
};
export default nextConfig;
