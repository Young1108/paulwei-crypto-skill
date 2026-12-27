const form = document.querySelector("form");
const feedback = form.querySelector('[role="alert"]');

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  feedback.textContent = "";
  try {
    const response = await fetch("/login", {
      method: "POST",
      headers: { "X-Paper-CSRF": "1" },
      body: new URLSearchParams(new FormData(form)),
    });
    if (response.ok) {
      window.location.replace("/");
      return;
    }
    feedback.textContent = response.status === 429
      ? "登录过于频繁，请稍后重试。连续失败 5 次将锁定 15 分钟。"
      : "登录失败，请检查用户名和密码。";
  } catch {
    feedback.textContent = "无法连接服务器，请稍后重试。";
  } finally {
    button.disabled = false;
  }
});
