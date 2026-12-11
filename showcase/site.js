const button = document.getElementById("copy-command"),
  status = document.getElementById("copy-status");
button?.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(
      document.getElementById("install-command").textContent,
    );
    status.textContent = "Commands copied.";
  } catch {
    status.textContent = "Select and copy the commands above.";
  }
});
