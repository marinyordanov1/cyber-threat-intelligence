document.addEventListener("DOMContentLoaded", () => {
  const refreshButton = document.getElementById("refresh-button");
  const refreshStatus = document.getElementById("refresh-status");

  if (!refreshButton || !refreshStatus) {
    return;
  }

  refreshButton.addEventListener("click", async () => {
    refreshButton.disabled = true;
    refreshButton.textContent = "Refreshing...";
    refreshStatus.textContent = "Refreshing passive sources. Existing cached data will remain available on failure.";

    try {
      const response = await fetch("/api/v1/refresh?force=true", {
        method: "POST",
        headers: {
          Accept: "application/json",
        },
      });

      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.message || "Refresh request failed");
      }

      const statuses = payload.results
        .map((result) => `${result.source.toUpperCase()}: ${result.status}`)
        .join(" | ");
      refreshStatus.textContent = `Refresh completed. ${statuses}`;
      window.setTimeout(() => window.location.reload(), 900);
    } catch (error) {
      refreshStatus.textContent = `Refresh failed: ${error.message}`;
      refreshButton.disabled = false;
      refreshButton.textContent = "Refresh Feeds";
    }
  });
});
