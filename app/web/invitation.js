/* Address for guests and its QR code. `url` is null when the brain does not know its address
   yet. It is `editable` only on the computer with the container, opened as localhost. */
export async function loadInvitation() {
  const { url, editable } = await (await fetch('/invitation')).json();
  return { url, editable, code: url && `/invitation.svg?url=${encodeURIComponent(url)}` };
}

/* Returns false when it is not an address in the home network. */
export async function saveAddress(address) {
  const response = await fetch('/invitation', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ address }),
  });
  return response.ok;
}
