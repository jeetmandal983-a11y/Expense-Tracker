
document.addEventListener("DOMContentLoaded", function () {

    // Dashboard Chart
    const chartElement = document.getElementById("financeChart");

    if (chartElement && typeof Chart !== "undefined") {
        const income = Number(chartElement.dataset.income || 0);
        const expense = Number(chartElement.dataset.expense || 0);

        new Chart(chartElement, {
            type: "doughnut",
            data: {
                labels: ["Income", "Expenses"],
                datasets: [{
                    data: [income, expense],
                    backgroundColor: ["#0f9d91", "#f28b68"],
                    borderWidth: 0,
                    hoverOffset: 7
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: "bottom"
                    }
                }
            }
        });
    }

});
