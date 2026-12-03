// 公共前端脚本：登录态、请求封装、导航与提示。

const Auth = {
  get token() { return localStorage.getItem('academic_token'); },
  get user() {
    const raw = localStorage.getItem('academic_user');
    return raw ? JSON.parse(raw) : null;
  },
  set(token, user) {
    localStorage.setItem('academic_token', token);
    localStorage.setItem('academic_user', JSON.stringify(user));
  },
  clear() {
    localStorage.removeItem('academic_token');
    localStorage.removeItem('academic_user');
  },
};

async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
  if (Auth.token) headers['Authorization'] = 'Bearer ' + Auth.token;
  const resp = await fetch(path, {
    ...options,
    headers,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  let data = null;
  try { data = await resp.json(); } catch (e) { data = {}; }
  if (!resp.ok) {
    throw new Error(data.detail || `请求失败（${resp.status}）`);
  }
  return data;
}

function esc(text) {
  const div = document.createElement('div');
  div.textContent = text == null ? '' : String(text);
  return div.innerHTML;
}

function toast(message, type = 'warn') {
  const box = document.createElement('div');
  box.className = 'tag ' + (type === 'ok' ? 'ok' : 'warn');
  box.style.cssText = 'position:fixed;top:18px;right:18px;z-index:99;padding:10px 16px;';
  box.textContent = message;
  document.body.appendChild(box);
  setTimeout(() => box.remove(), 2600);
}

function isAdmin() {
  const user = Auth.user;
  return user && user.role === 'admin';
}

// 顶部用户区与导航高亮（按角色显隐后台栏目）
function mountTopbar() {
  const nav = document.querySelector('.topbar nav');
  if (nav) {
    const path = location.pathname;
    nav.querySelectorAll('a').forEach(a => {
      const adminOnly = a.hasAttribute('data-admin');
      if (adminOnly && !isAdmin()) { a.style.display = 'none'; return; }
      if (a.getAttribute('href') === path) a.classList.add('active');
    });
  }
  const userBox = document.getElementById('user-box');
  if (!userBox) return;
  const user = Auth.user;
  if (user) {
    userBox.innerHTML = `
      <span class="muted">${esc(user.display_name || user.username)}</span>
      <button id="btn-logout">退出</button>`;
    document.getElementById('btn-logout').onclick = async () => {
      await api('/api/auth/logout', { method: 'POST' }).catch(() => {});
      Auth.clear();
      location.href = '/login';
    };
  } else {
    userBox.innerHTML = `<a href="/login">登录</a>`;
  }
}

// 页面级守卫：标记 data-guard-admin 的页面仅管理员可访问
function guardAdminPage() {
  if (document.body.hasAttribute('data-guard-admin') && !isAdmin()) {
    location.href = '/';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  guardAdminPage();
  mountTopbar();
});
