(function () {
    "use strict";

    const toggle = document.getElementById("auth-toggle");
    const form = document.getElementById("auth-form");
    const modeButton = document.getElementById("auth-mode");
    const status = document.getElementById("auth-status");
    const userBox = document.getElementById("auth-user");
    const formBox = document.getElementById("auth-form-box");
    const signOut = document.getElementById("auth-signout");
    const progressSignOut = document.getElementById("sign-out");
    if (!toggle || !form) return;

    let mode = "signin";
    function setStatus(message, isError) {
        status.textContent = message || "";
        status.className = isError ? "small text-danger mb-2" : "small text-success mb-2";
    }

    function updateMode() {
        const signup = mode === "signup";
        document.getElementById("auth-submit").textContent = signup ? "Зарегистрироваться" : "Войти";
        modeButton.textContent = signup ? "Уже есть аккаунт" : "Создать аккаунт";
        document.getElementById("auth-password").setAttribute("autocomplete", signup ? "new-password" : "current-password");
    }

    async function request(url, options) {
        const response = await fetch(url, Object.assign({
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin"
        }, options || {}));
        const data = await response.json().catch(function () { return {}; });
        if (!response.ok) throw new Error(data.error || "Не удалось выполнить запрос.");
        return data;
    }

    async function refresh() {
        const data = await request("/api/auth/me");
        if (data.user) {
            toggle.textContent = data.user.email;
            formBox.hidden = true;
            userBox.hidden = false;
            document.getElementById("auth-user-email").textContent = data.user.email;
        } else {
            toggle.textContent = "Войти";
            formBox.hidden = false;
            userBox.hidden = true;
        }
    }

    form.addEventListener("submit", async function (event) {
        event.preventDefault();
        setStatus("Подождите…", false);
        try {
            await request(mode === "signup" ? "/api/auth/signup" : "/api/auth/signin", {
                method: "POST",
                body: JSON.stringify({
                    email: document.getElementById("auth-email").value,
                    password: document.getElementById("auth-password").value
                })
            });
            window.location.reload();
        } catch (error) {
            setStatus(error.message, true);
        }
    });

    modeButton.addEventListener("click", function () {
        mode = mode === "signin" ? "signup" : "signin";
        setStatus("", false);
        updateMode();
    });

    async function logout(event) {
        if (event) event.preventDefault();
        await request("/api/auth/signout", { method: "POST" });
        window.location.reload();
    }
    if (signOut) signOut.addEventListener("click", logout);
    if (progressSignOut) progressSignOut.addEventListener("click", logout);
    refresh().catch(function () { setStatus("Не удалось проверить сессию.", true); });
    updateMode();
})();
