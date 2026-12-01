const $ = id => document.getElementById(id);
const numbers = new Intl.NumberFormat('en-US');
const format = value => numbers.format(value);
const set = (id, value) => { $(id).textContent = value; };

function node(tag, text, cls) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (cls) element.className = cls;
  return element;
}

function preference(key, value) {
  try {
    if (value == null) return localStorage.getItem(`handoff.${key}`);
    localStorage.setItem(`handoff.${key}`, value);
  } catch {
    return null;
  }
}

async function api(action, data) {
  const options = data ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) } : {};
  const response = await fetch(`/api/${action}`, options);
  const result = await response.json();
  if (!response.ok) throw new Error(document.documentElement.lang === 'en' && result.errorEn || result.error);
  return result;
}

function message(id, text = '') {
  set(id, text);
  $(id).hidden = !text;
}

async function copyText(text, element) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const details = element.closest('details');
    if (details) details.open = true;
    const range = document.createRange();
    range.selectNodeContents(element);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    element.focus();
    return false;
  }
}

function routeLegacyLink() {
  if (['#workbench', '#report', '#routines'].includes(location.hash)) history.replaceState(null, '', '#galaxy');
}

addEventListener('hashchange', routeLegacyLink);
routeLegacyLink();
