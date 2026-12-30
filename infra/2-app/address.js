// Runs at CloudFront before each request. Every page is a folder with an index.html in it.
// web/serve.mjs runs this same file, so the tests on my computer cover it.
function handler(event) {
  var request = event.request;
  var path = request.uri;
  if (path.endsWith("/")) {
    request.uri = path + "index.html";
  } else if (/^\/[a-z0-9]+(-[a-z0-9]+)*(\/[a-z0-9]+(-[a-z0-9]+)*)*$/.test(path)) {
    // Only plain page names, so an address like //other.site can't send a visitor elsewhere.
    return {
      statusCode: 301,
      statusDescription: "Moved Permanently",
      headers: { location: { value: path + "/" } },
    };
  }
  return request;
}
