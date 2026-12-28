(() => {
    const status = document.getElementById("telegram-reset-status");
    const retry = document.getElementById("telegram-reset-retry");
    const clearing = document.getElementById("telegram-reset-clearing").textContent;
    const failed = document.getElementById("telegram-reset-failed").textContent;
    const blocked = document.getElementById("telegram-reset-blocked").textContent;

    function deleteDatabase(name) {
        return new Promise((resolve, reject) => {
            const request = window.indexedDB.deleteDatabase(name);
            request.onsuccess = () => resolve();
            request.onerror = () => reject(request.error || new Error("IndexedDB deletion failed."));
            request.onblocked = () => reject(Object.assign(new Error("Blocked"), { code: "blocked" }));
        });
    }

    async function reset() {
        retry.hidden = true;
        status.textContent = clearing;
        try {
            window.localStorage.clear();
            window.sessionStorage.clear();
            if (window.indexedDB) {
                const names = new Set([document.body.dataset.database]);
                if (typeof window.indexedDB.databases === "function") {
                    const databases = await window.indexedDB.databases();
                    for (const database of databases) {
                        if (database.name?.startsWith("pos-self-order-")) {
                            names.add(database.name);
                        }
                    }
                }
                for (const name of names) {
                    if (name && name !== "pos-self-order-") {
                        await deleteDatabase(name);
                    }
                }
            }
            window.location.replace(document.body.dataset.target);
        } catch (error) {
            status.textContent = error?.code === "blocked" ? blocked : failed;
            retry.hidden = false;
        }
    }

    retry.addEventListener("click", reset);
    reset();
})();
