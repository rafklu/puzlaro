/* The computer with the container opens the app as localhost, which no phone can do.
   Here it learns its address in the home network, for the QR code. */
import { cameFromApp } from '/back.js';
import { t, translatePage } from '/i18n.js';
import { loadInvitation, saveAddress } from '/invitation.js';

const $ = id => document.getElementById(id);

translatePage();
// It opens from the QR code. In a pause everything is grey, here too.
if (location.search === '?paused') document.documentElement.classList.add('paused');
const { url, editable } = await loadInvitation();
if (!editable) location.replace('/');
if (url) $('address').value = new URL(url).hostname;

$('form').addEventListener('submit', async event => {
  event.preventDefault();
  const saved = await saveAddress($('address').value.trim()).catch(() => false);
  if (saved && cameFromApp()) history.back();
  else if (saved) location.replace('/');
  else $('problem').textContent = t('guest.wrong');
});
