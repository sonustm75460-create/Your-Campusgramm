const $ = (id) => document.getElementById(id);
let mode = "login",
  me = null,
  chatId = null,
  commentPost = null,
  people = [];
function toast(t) {
  let e = $("toast");
  e.textContent = t;
  e.classList.add("show");
  setTimeout(() => e.classList.remove("show"), 2600);
}
async function api(url, opt = {}) {
  let r = await fetch(url, { credentials: "same-origin", ...opt });
  let d = await r.json();
  if (!r.ok) throw Error(d.message || "Request failed");
  return d;
}
const json = (data) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});
function esc(s) {
  return String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
}
function setMode(m) {
  mode = m;
  $("loginTab").classList.toggle("selected", m === "login");
  $("registerTab").classList.toggle("selected", m === "register");
  $("name").classList.toggle("hide", m !== "register");
}
$("loginTab").onclick = () => setMode("login");
$("registerTab").onclick = () => setMode("register");
$("authForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    let d = await api(
      mode === "login" ? "/api/login" : "/api/register",
      json({
        name: $("name").value,
        email: $("email").value,
        password: $("password").value,
      }),
    );
    me = d.user;
    showApp();
    toast(d.message);
  } catch (x) {
    toast(x.message);
  }
};
async function boot() {
  try {
    let d = await api("/api/me");
    if (d.user) {
      me = d.user;
      showApp();
    }
  } catch (e) {}
}
function showApp() {
  $("auth").classList.add("hide");
  $("app").classList.remove("hide");
  $("hello").textContent = "Welcome, " + me.name;
  page("home");
}
function page(p) {
  document.querySelectorAll(".page").forEach((x) => x.classList.add("hide"));
  $(p + "Page").classList.remove("hide");
  document
    .querySelectorAll("aside button[data-page]")
    .forEach((x) => x.classList.toggle("active", x.dataset.page === p));
  if (p === "home") {
    loadFeed();
    loadStories();
  }
  if (p === "messages") loadPeople();
  if (p === "notifications") loadNotifications();
  if (p === "profile") loadProfile();
}
document
  .querySelectorAll("aside button[data-page]")
  .forEach((b) => (b.onclick = () => page(b.dataset.page)));
$("logout").onclick = async () => {
  await api("/api/logout", { method: "POST" });
  location.reload();
};
$("sharePost").onclick = async () => {
  let f = new FormData();
  f.append("caption", $("caption").value);
  if ($("media").files[0]) f.append("media", $("media").files[0]);
  try {
    await api("/api/posts", { method: "POST", body: f });
    $("caption").value = "";
    $("media").value = "";
    toast("Post shared!");
    loadFeed();
  } catch (e) {
    toast(e.message);
  }
};
async function loadFeed() {
  try {
    let d = await api("/api/posts");
    $("feed").innerHTML = d.posts.length
      ? d.posts
          .map(
            (p) =>
              `<article class="panel post"><div class="posthead"><div class="avatar">${esc(p.name[0].toUpperCase())}</div><div><b>${esc(p.name)}</b><br><small>${new Date(p.created_at).toLocaleString()}</small></div></div>${p.media ? (p.media_type === "video" ? `<video class="postmedia" controls src="${p.media}"></video>` : `<img class="postmedia" src="${p.media}">`) : ""}<div class="caption">${esc(p.caption)}</div><div class="actions"><button class="${p.liked ? "liked" : ""}" onclick="like(${p.id})">${p.liked ? "♥" : "♡"} ${p.likes} Like</button><button onclick="comments(${p.id})">▢ ${p.comments} Comment</button><button onclick="share(${p.id})">↗ Share</button></div></article>`,
          )
          .join("")
      : '<div class="panel">No posts yet. Share the first campus post!</div>';
  } catch (e) {
    toast(e.message);
  }
}
window.like = async (id) => {
  try {
    await api(`/api/posts/${id}/like`, { method: "POST" });
    loadFeed();
  } catch (e) {
    toast(e.message);
  }
};
window.share = async (id) => {
  let s = location.origin + "/#post-" + id;
  try {
    await navigator.clipboard.writeText(s);
    toast("Link copied");
  } catch (e) {
    prompt("Copy link", s);
  }
};
window.comments = async (id) => {
  commentPost = id;
  $("commentsModal").classList.remove("hide");
  await loadComments();
};
async function loadComments() {
  let d = await api(`/api/posts/${commentPost}/comments`);
  $("comments").innerHTML = d.comments.length
    ? d.comments
        .map((c) => `<p><b>${esc(c.name)}</b> ${esc(c.text)}</p>`)
        .join("")
    : "<p>No comments yet.</p>";
}
$("closeModal").onclick = () => $("commentsModal").classList.add("hide");
$("commentForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api(
      `/api/posts/${commentPost}/comments`,
      json({ text: $("commentText").value }),
    );
    $("commentText").value = "";
    await loadComments();
    loadFeed();
  } catch (x) {
    toast(x.message);
  }
};
async function loadStories() {
  try {
    let d = await api("/api/stories");
    $("stories").innerHTML =
      `<label class="story"><div class="ring"><span>＋</span></div>Add Story<input id="storyFile" type="file" accept="image/*,video/mp4,video/webm" hidden></label>` +
      d.stories
        .map(
          (s) =>
            `<div class="story" onclick="viewStory('${s.media}','${s.media_type}')"><div class="ring"><span>${esc(s.name[0].toUpperCase())}</span></div>${esc(s.name)}</div>`,
        )
        .join("");
    $("storyFile").onchange = async (e) => {
      let f = new FormData();
      f.append("media", e.target.files[0]);
      try {
        await api("/api/stories", { method: "POST", body: f });
        toast("Story added for 24 hours");
        loadStories();
      } catch (x) {
        toast(x.message);
      }
    };
  } catch (e) {}
}
window.viewStory = (url, type) => {
  let w = window.open("", "_blank");
  if (w)
    w.document.write(
      type === "video"
        ? `<video src="${url}" controls autoplay style="max-width:95vw;max-height:90vh"></video>`
        : `<img src="${url}" style="max-width:95vw;max-height:90vh">`,
    );
};
async function loadPeople() {
  try {
    let d = await api("/api/users");
    people = d.users;
    $("people").innerHTML = people.length
      ? people
          .map(
            (u) =>
              `<div class="person" onclick="openChat(${u.id},'${esc(u.name)}')">👤 ${esc(u.name)}</div>`,
          )
          .join("")
      : "Create another account in a second browser to test chat.";
  } catch (e) {
    toast(e.message);
  }
}
window.openChat = async (id, name) => {
  chatId = id;
  $("chatTitle").textContent = name;
  loadMessages();
};
async function loadMessages() {
  if (!chatId) return;
  try {
    let d = await api(`/api/messages/${chatId}`);
    $("chatMessages").innerHTML = d.messages
      .map(
        (m) =>
          `<div class="bubble ${m.sender_id === me.id ? "mine" : ""}">${esc(m.text)}<br><small>${new Date(m.created_at).toLocaleTimeString()}</small></div>`,
      )
      .join("");
    $("chatMessages").scrollTop = $("chatMessages").scrollHeight;
  } catch (e) {}
}
$("sendForm").onsubmit = async (e) => {
  e.preventDefault();
  if (!chatId || !$("message").value.trim()) return;
  try {
    await api(`/api/messages/${chatId}`, json({ text: $("message").value }));
    $("message").value = "";
    loadMessages();
  } catch (x) {
    toast(x.message);
  }
};
async function loadNotifications() {
  try {
    let d = await api("/api/notifications");
    $("notifications").innerHTML = d.notifications.length
      ? d.notifications
          .map(
            (n) =>
              `<div class="notice"><b>${esc(n.actor_name || "Campusgramm")}</b> ${esc(n.message)} <small>${new Date(n.created_at).toLocaleString()}</small></div>`,
          )
          .join("")
      : "No notifications yet.";
  } catch (e) {
    toast(e.message);
  }
}
async function loadProfile() {
  try {
    let d = await api("/api/profile"),
      u = d.user;
    $("profile").innerHTML =
      `<div class="profile"><div class="cap">🎓</div><h2>${esc(u.name)}</h2><p>${esc(u.email)}</p><p>${esc(u.bio || "Welcome to my campus profile!")}</p><h3>${d.posts} Posts</h3><form id="editProfile"><input id="editName" value="${esc(u.name)}" placeholder="Name"><textarea id="editBio" placeholder="Bio">${esc(u.bio)}</textarea><button class="primary">Save Profile</button></form></div>`;
    $("editProfile").onsubmit = async (e) => {
      e.preventDefault();
      try {
        let x = await api(
          "/api/profile",
          json({ name: $("editName").value, bio: $("editBio").value }),
        );
        me = x.user;
        $("hello").textContent = "Welcome, " + me.name;
        toast("Profile saved");
        loadProfile();
      } catch (x) {
        toast(x.message);
      }
    };
  } catch (e) {
    toast(e.message);
  }
}
setInterval(() => {
  if (!$("messagesPage").classList.contains("hide") && chatId) loadMessages();
  if (!$("homePage").classList.contains("hide")) loadStories();
}, 4000);
boot();
