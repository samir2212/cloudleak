import { defineCloudflareConfig } from "@opennextjs/cloudflare";

// The page is fully static (prerendered at build time), so no incremental cache is needed.
export default defineCloudflareConfig();
