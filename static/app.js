const authView = document.querySelector("#auth-view");
const dashboardView = document.querySelector("#dashboard-view");
const authForm = document.querySelector("#auth-form");
const authMessage = document.querySelector("#auth-message");
const displayNameField = document.querySelector("#display-name-field");
const tabs = [...document.querySelectorAll(".tab")];
let authMode = "login";

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Something went wrong.");
  }
  return data;
}

tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    authMode = tab.dataset.mode;
    tabs.forEach((item) => item.classList.toggle("active", item === tab));
    displayNameField.hidden = authMode === "login";
    authForm.querySelector("button").textContent =
      authMode === "login" ? "Sign in" : "Create account";
    authForm.password.autocomplete =
      authMode === "login" ? "current-password" : "new-password";
    authMessage.textContent = "";
  });
});

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(authForm);
  const payload = {
    username: form.get("username"),
    password: form.get("password"),
  };
  if (authMode === "register") {
    payload.display_name = form.get("display_name");
  }

  try {
    authMessage.textContent = "";
    await api(`/api/${authMode}`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    authForm.reset();
    await loadDashboard();
  } catch (error) {
    authMessage.textContent = error.message;
  }
});

document.querySelector("#logout-button").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST", body: "{}" });
  showAuth();
});

document.querySelector("#wishlist-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = event.currentTarget.elements.text;
  try {
    await api("/api/wishlist", {
      method: "POST",
      body: JSON.stringify({ text: input.value }),
    });
    input.value = "";
    await loadWishlist();
  } catch (error) {
    alert(error.message);
  }
});

document.querySelector("#draw-button").addEventListener("click", async () => {
  try {
    await api("/api/draw", { method: "POST", body: "{}" });
    await loadDashboard();
  } catch (error) {
    alert(error.message);
  }
});

function showAuth() {
  authView.hidden = false;
  dashboardView.hidden = true;
}

function showDashboard() {
  authView.hidden = true;
  dashboardView.hidden = false;
}

async function loadDashboard() {
  try {
    const me = await api("/api/me");
    if (!me.user) {
      showAuth();
      return;
    }

    showDashboard();
    document.querySelector("#welcome-name").textContent = me.user.display_name;
    document.querySelector("#draw-button").hidden =
      !me.user.is_organizer || me.draw_complete;
    await Promise.all([loadWishlist(), loadUsers(), loadAssignment()]);
  } catch (error) {
    showAuth();
  }
}

async function loadWishlist() {
  const data = await api("/api/wishlist");
  const list = document.querySelector("#wishlist-items");
  list.replaceChildren();
  document.querySelector("#wishlist-count").textContent =
    `${data.items.length} ${data.items.length === 1 ? "item" : "items"}`;

  if (data.items.length === 0) {
    list.innerHTML = '<li class="empty">No ideas yet. Add your first gift idea.</li>';
    return;
  }

  data.items.forEach((item) => {
    const li = document.createElement("li");
    const text = document.createElement("span");
    text.textContent = item.text;
    const remove = document.createElement("button");
    remove.className = "delete-button";
    remove.textContent = "Remove";
    remove.addEventListener("click", async () => {
      await api(`/api/wishlist/${item.id}`, {
        method: "DELETE",
        body: "{}",
      });
      await loadWishlist();
    });
    li.append(text, remove);
    list.append(li);
  });
}

async function loadUsers() {
  const data = await api("/api/users");
  const list = document.querySelector("#participant-list");
  list.replaceChildren();
  document.querySelector("#participant-count").textContent =
    `${data.users.length} ${data.users.length === 1 ? "person" : "people"}`;
  data.users.forEach((person) => {
    const li = document.createElement("li");
    li.textContent = person.display_name;
    list.append(li);
  });
}

async function loadAssignment() {
  const data = await api("/api/assignment");
  const status = document.querySelector("#draw-status");
  const assignment = document.querySelector("#assignment");

  if (!data.assignment) {
    status.hidden = false;
    assignment.hidden = true;
    return;
  }

  status.hidden = true;
  assignment.hidden = false;
  assignment.innerHTML = "";
  const heading = document.createElement("h4");
  heading.textContent = `You are gifting ${data.assignment.recipient.display_name}`;
  assignment.append(heading);

  const intro = document.createElement("p");
  intro.textContent = "Here is their wishlist:";
  assignment.append(intro);

  const list = document.createElement("ul");
  if (data.assignment.wishlist.length === 0) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "They have not added any ideas yet.";
    list.append(empty);
  } else {
    data.assignment.wishlist.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item.text;
      list.append(li);
    });
  }
  assignment.append(list);
}

loadDashboard();
