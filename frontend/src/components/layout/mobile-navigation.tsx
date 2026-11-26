"use client";

import { useEffect, useRef } from "react";

import { Menu, X } from "lucide-react";

import { Sidebar } from "@/components/layout/sidebar";

export function MobileNavigation() {

  const dialogRef =
    useRef<HTMLDialogElement>(null);

  const triggerRef =
    useRef<HTMLButtonElement>(null);

  function openMenu() {

    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }
  }

  function closeMenu() {

    const dialog = dialogRef.current;

    if (dialog?.open) {
      dialog.close();
    }
  }

  useEffect(() => {

    const desktop = window.matchMedia(
      "(min-width: 1024px)"
    );

    function handleResize() {
      if (desktop.matches) {
        dialogRef.current?.close();
      }
    }

    desktop.addEventListener(
      "change",
      handleResize
    );

    return () => {

      desktop.removeEventListener(
        "change",
        handleResize
      );

    };

  }, []);

  return (
    <div className="shrink-0 lg:hidden">

      <button
        ref={triggerRef}
        type="button"
        aria-label="Open navigation menu"
        aria-haspopup="dialog"
        aria-controls="mobile-navigation"
        onClick={openMenu}
        className="flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-600"
      >

        <Menu
          className="h-5 w-5"
          aria-hidden="true"
        />

      </button>

      <dialog
        ref={dialogRef}
        id="mobile-navigation"
        aria-label="Mobile navigation"
        onClose={() => {
          triggerRef.current?.focus();
        }}
        onClick={(event) => {
          if (event.target === event.currentTarget) {
            closeMenu();
          }
        }}
        className="mobile-navigation-dialog fixed inset-y-0 left-0 m-0 h-dvh max-h-none w-[min(85vw,320px)] max-w-none overflow-hidden border-0 bg-[#0f2036] p-0 text-white"
      >

        <div className="flex h-full min-h-0 flex-col">

          <div className="flex shrink-0 items-center justify-between border-b border-white/10 px-4 py-2">

            <span className="text-xs font-medium text-slate-300">
              Navigation
            </span>

            <button
              type="button"
              aria-label="Close navigation menu"
              onClick={closeMenu}
              className="flex h-11 w-11 items-center justify-center rounded-lg text-white hover:bg-white/10"
            >

              <X
                className="h-5 w-5"
                aria-hidden="true"
              />

            </button>

          </div>

          <Sidebar
            className="h-auto min-h-0 w-full flex-1"
            onNavigate={closeMenu}
          />

        </div>

      </dialog>

    </div>
  );
}
