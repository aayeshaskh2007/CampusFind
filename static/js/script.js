
let selectedFilter = "all";

// Combined Search and Filter
function applyFilters() {
    const searchValue = document
        .getElementById("searchInput")
        .value.toLowerCase()
        .trim();

    const cards = document.querySelectorAll(".item-card");

    cards.forEach(function(card) {
        const itemDetails = card.dataset.search.toLowerCase();

        const isLost = card.querySelector(".lost-tag");
        const isFound = card.querySelector(".found-tag");

        const matchesSearch = itemDetails.includes(searchValue);

        let matchesFilter = false;

        if (selectedFilter === "all") {
            matchesFilter = true;
        } 
        else if (selectedFilter === "lost" && isLost) {
            matchesFilter = true;
        } 
        else if (selectedFilter === "found" && isFound) {
            matchesFilter = true;
        }

        if (matchesSearch && matchesFilter) {
            card.style.display = "block";
        } else {
            card.style.display = "none";
        }
    });
}

// Search function
function searchItems() {
    applyFilters();
}

// Filter function
function filterItems(type) {
    selectedFilter = type;
    applyFilters();
}

// Automatically search while typing or clearing
const searchInput = document.getElementById("searchInput");

if (searchInput) {
    searchInput.addEventListener("input", applyFilters);
}


const reportForm = document.querySelector("form");

if (reportForm && document.getElementById("submitBtn")) {
    reportForm.addEventListener("submit", function() {
        const submitBtn = document.getElementById("submitBtn");

        submitBtn.disabled = true;
        submitBtn.textContent = "Submitting...";
    });
}

console.log("Report JavaScript connected!");