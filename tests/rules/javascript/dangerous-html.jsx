export function Comment({ comment }) {
  // ruleid: d3a-js-dangerous-html
  return <div dangerouslySetInnerHTML={{ __html: comment.body }} />;
}

export function Static() {
  // ok: d3a-js-dangerous-html
  return <div dangerouslySetInnerHTML={{ __html: "<b>hi</b>" }} />;
}
