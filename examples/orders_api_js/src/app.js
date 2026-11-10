const { createOrder } = require('./orderService');
function processOrder(items) {
  const order = createOrder(items);
  return { success: true, order: order };
}
module.exports = { processOrder };
