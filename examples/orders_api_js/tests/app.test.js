const { processOrder } = require('../src/app');

test('process order', () => {
  const result = processOrder([{ price: 5, qty: 3 }]);
  expect(result.success).toBe(true);
});
