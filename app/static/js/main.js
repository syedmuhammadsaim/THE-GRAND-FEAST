/**
 * THE GRAND FEAST — Frontend UI Interactions (ES6+)
 */
(() => {
    "use strict";

    // Navbar scroll elevation
    const navbar = document.querySelector(".tgf-navbar");
    if (navbar) {
        const onScroll = () => {
            navbar.classList.toggle("scrolled", window.scrollY > 16);
        };
        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();
    }

    // Toast notification helper
    window.tgfNotify = (message, variant = "success") => {
        const container = document.getElementById("tgfToastContainer");
        if (!container) return;

        const bgClass = variant === "error" ? "text-bg-danger" : "text-bg-dark";
        const icon = variant === "error" ? "bi-exclamation-triangle-fill" : "bi-check-circle-fill";
        const toastEl = document.createElement("div");
        toastEl.className = `toast align-items-center ${bgClass} border-0`;
        toastEl.setAttribute("role", "alert");
        toastEl.setAttribute("aria-live", "assertive");
        toastEl.setAttribute("aria-atomic", "true");
        toastEl.innerHTML = `
            <div class="d-flex">
                <div class="toast-body d-flex align-items-center gap-2">
                    <i class="bi ${icon} text-gold"></i>
                    <span></span>
                </div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        `;
        toastEl.querySelector("span").textContent = message;
        container.appendChild(toastEl);

        if (window.bootstrap && window.bootstrap.Toast) {
            const toast = new window.bootstrap.Toast(toastEl, { delay: 3500 });
            toast.show();
            toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
        }
    };

    // Newsletter subscription feedback (backend persistence wired in Phase 5/10)
    const newsletterForm = document.getElementById("tgfNewsletterForm");
    if (newsletterForm) {
        newsletterForm.addEventListener("submit", (event) => {
            event.preventDefault();
            const emailInput = newsletterForm.querySelector("input[type='email']");
            if (!emailInput || !emailInput.value.trim()) {
                window.tgfNotify("Please enter a valid email address.", "error");
                return;
            }
            window.tgfNotify("Thank you for subscribing to THE GRAND FEAST updates.");
            newsletterForm.reset();
        });
    }

    // Menu client-side filter & sort enhancement (works alongside server query params)
    const menuSearch = document.getElementById("menuSearchInput");
    const menuGrid = document.getElementById("menuItemsGrid");
    const menuSort = document.getElementById("menuSortSelect");
    const menuEmpty = document.getElementById("menuEmptyState");

    if (menuGrid && (menuSearch || menuSort)) {
        const filterAndSort = () => {
            const query = (menuSearch?.value || "").trim().toLowerCase();
            const cards = Array.from(menuGrid.querySelectorAll("[data-menu-item]"));
            let visibleCount = 0;

            cards.forEach((card) => {
                const name = (card.dataset.name || "").toLowerCase();
                const category = (card.dataset.category || "").toLowerCase();
                const desc = (card.dataset.description || "").toLowerCase();
                const matches = !query || name.includes(query) || category.includes(query) || desc.includes(query);
                card.classList.toggle("d-none", !matches);
                if (matches) visibleCount += 1;
            });

            if (menuSort) {
                const mode = menuSort.value;
                cards.sort((a, b) => {
                    const priceA = parseFloat(a.dataset.price || "0");
                    const priceB = parseFloat(b.dataset.price || "0");
                    const nameA = (a.dataset.name || "").toLowerCase();
                    const nameB = (b.dataset.name || "").toLowerCase();
                    if (mode === "price_asc") return priceA - priceB;
                    if (mode === "price_desc") return priceB - priceA;
                    if (mode === "name_asc") return nameA.localeCompare(nameB);
                    return 0;
                });
                cards.forEach((c) => menuGrid.appendChild(c));
            }

            if (menuEmpty) {
                menuEmpty.classList.toggle("d-none", visibleCount > 0);
            }
        };

        menuSearch?.addEventListener("input", filterAndSort);
        menuSort?.addEventListener("change", filterAndSort);
    }

    // Gallery category filter
    const galleryFilterBtns = document.querySelectorAll("[data-gallery-filter]");
    const galleryItems = document.querySelectorAll("[data-gallery-category]");
    if (galleryFilterBtns.length && galleryItems.length) {
        galleryFilterBtns.forEach((btn) => {
            btn.addEventListener("click", () => {
                const target = btn.dataset.galleryFilter;
                galleryFilterBtns.forEach((b) => b.classList.remove("active"));
                btn.classList.add("active");
                galleryItems.forEach((item) => {
                    const show = target === "all" || item.dataset.galleryCategory === target;
                    item.classList.toggle("d-none", !show);
                });
            });
        });
    }

    // Add-to-cart server API integration
    document.querySelectorAll("[data-add-to-cart]").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const productId = btn.dataset.productId || "";
            const itemName = btn.dataset.itemName || "Item";
            if (!productId || productId.startsWith("shw-")) {
                window.tgfNotify(`${itemName} is a showcase item — add live products via Admin to order.`, "error");
                return;
            }
            try {
                const res = await fetch("/api/cart/items", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ product_id: productId, quantity: 1 })
                });
                const data = await res.json();
                if (!res.ok) throw new Error(data.error?.message || "Could not add item to cart.");
                window.tgfNotify(`${itemName} added to cart (Total: PKR ${data.cart.total_pkr.toLocaleString()}).`);
            } catch (err) {
                window.tgfNotify(err.message, "error");
            }
        });
    });
})();
