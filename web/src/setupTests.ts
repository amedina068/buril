import { configure } from '@testing-library/react'

// Coverage, lazy page chunks and a loaded machine make the tests slower.
// A find or a waitFor waits up to 15 s. The test timeout is 20 s.
configure({ asyncUtilTimeout: 15_000 })

// jsdom has no showModal() or close(). These stand-ins only set the open attribute.
// The node environment of lint.test.ts has no DOM.
if (typeof HTMLDialogElement !== 'undefined') {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute('open', '')
  }
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute('open')
  }
}
