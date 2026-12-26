/* "Wróć" on a page of its own does the same as the "back" gesture of the phone. The address in the
   link is for somebody who opened the page directly. */
export const cameFromApp = () => history.length > 1 && document.referrer.startsWith(`${location.origin}/`);

const back = document.getElementById('back');
back?.addEventListener('click', event => {
  if (!cameFromApp()) return;
  event.preventDefault();
  history.back();
});
