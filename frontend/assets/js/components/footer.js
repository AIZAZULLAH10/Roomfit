/**
 * footer.js — shared footer component
 */
export function renderFooter(depth = "root") {
  const b = depth === "pages" ? "../" : "";
  return `
    <footer class="footer">
      <div class="container">
        <div class="footer__grid">
          <div class="footer__brand">
            <a href="${b}index.html" class="navbar__logo">
              <span class="logo-accent">Smart</span>RoomMatch
            </a>
            <p>An AI-powered furniture recommendation platform that analyses your room using OpenCV, ArUco markers and Gemini Vision to suggest perfectly matched furniture.</p>
          </div>

          <div class="footer__col">
            <h4>Navigation</h4>
            <ul>
              <li><a href="${b}index.html">Home</a></li>
              <li><a href="${b}pages/products.html">Products</a></li>
              <li><a href="${b}pages/scanner.html">Room Scanner</a></li>
              <li><a href="${b}pages/about.html">About</a></li>
              <li><a href="${b}pages/contact.html">Contact</a></li>
            </ul>
          </div>

          <div class="footer__col">
            <h4>Categories</h4>
            <ul>
              <li><a href="${b}pages/products.html?category=Living+Room">Living Room</a></li>
              <li><a href="${b}pages/products.html?category=Bedroom">Bedroom</a></li>
              <li><a href="${b}pages/products.html?category=Dining+Room">Dining Room</a></li>
              <li><a href="${b}pages/products.html?category=Office">Office</a></li>
              <li><a href="${b}pages/products.html?category=Outdoor">Outdoor</a></li>
            </ul>
          </div>

          <div class="footer__col">
            <h4>Project Info</h4>
            <ul>
              <li><a href="${b}pages/about.html">About the FYP</a></li>
              <li><a href="${b}pages/contact.html">Contact Us</a></li>
              <li><a href="${b}pages/scanner.html">Try the Scanner</a></li>
            </ul>
          </div>
        </div>
      </div>

      <div class="container">
        <div class="footer__bottom">
          <p>© 2026 SmartRoomMatch. All rights reserved.</p>
          <p>Final Year Project — COMSATS University Islamabad, Abbottabad Campus</p>
        </div>
      </div>
    </footer>`;
}
