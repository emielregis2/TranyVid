"use strict";
// Lightweight service worker; browser access stays limited to activeTab and loopback.
chrome.runtime.onInstalled.addListener(() => {
  chrome.action.setTitle({title:"TranyVid — Video Manager"});
});
