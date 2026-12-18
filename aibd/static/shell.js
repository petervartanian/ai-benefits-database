// What every page in the new manner shares: the information symbol and its list.
(function () {
  "use strict";
  // The information symbol lists its four links on a press. Escape or a press elsewhere shuts the list.
  var info = document.querySelector("[data-info]");
  var infoList = info && document.getElementById(info.getAttribute("aria-controls"));
  if (info && infoList) {
    var shut = function () {
      infoList.hidden = true;
      info.setAttribute("aria-expanded", "false");
    };
    info.addEventListener("click", function (event) {
      event.preventDefault();
      if (infoList.hidden) {
        infoList.hidden = false;
        info.setAttribute("aria-expanded", "true");
      } else {
        shut();
      }
    });
    info.addEventListener("keydown", function (event) {
      if (event.key === " ") {
        event.preventDefault();
        info.click();
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !infoList.hidden) {
        shut();
        info.focus();
      }
    });
    document.addEventListener("click", function (event) {
      if (!infoList.hidden && !info.contains(event.target) && !infoList.contains(event.target)) shut();
    });
  }
})();
