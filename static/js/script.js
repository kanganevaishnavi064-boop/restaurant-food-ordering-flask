const paymentMethod = document.getElementById("payment_method");
const upiBox = document.getElementById("upi-box");

if (paymentMethod && upiBox) {
    function showPaymentOption() {
        if (paymentMethod.value === "UPI Payment") {
            upiBox.style.display = "block";
        } else {
            upiBox.style.display = "none";
        }
    }

    paymentMethod.addEventListener("change", showPaymentOption);

    showPaymentOption();
}