// www.petervartanian.xyz/x?y moves to https://petervartanian.xyz/x?y, as on GitHub Pages.
export default {
  fetch(request) {
    const url = new URL(request.url);
    url.protocol = 'https:';
    url.hostname = 'petervartanian.xyz';
    url.port = '';
    return Response.redirect(url.toString(), 301);
  },
};
