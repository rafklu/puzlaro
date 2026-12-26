/* The computer with the container opens the app as localhost, which no phone can do.
   Here it learns its address in the home network, for the QR code. */
import { t, translatePage } from '/i18n.js';
import { loadInvitation, saveAddress } from '/invitation.js';

const $ = id => document.getElementById(id);

translatePage();
const { url, editable } = await loadInvitation();
if (!editable) location.replace('/');
if (url) $('address').value = new URL(url).hostname;

$('form').addEventListener('submit', async event => {
  event.preventDefault();
  const saved = await saveAddress($('address').value.trim()).catch(() => false);
  if (saved) location.href = '/';
  else $('problem').textContent = t('guest.wrong');
});
